import pathlib, shutil, sys
racine, option = pathlib.Path(sys.argv[1]), sys.argv[2]
DIFFS = {
    "dist/cloud-api/anthropic/anthropic-llm.js": r'''
@@ -40,7 +40,6 @@
 const fs = __importStar(require("fs"));
 const path = __importStar(require("path"));
 const moment_1 = __importDefault(require("moment"));
-const lodash_1 = require("lodash");
 const llm_config_1 = require("../../config/llm-config");
 const llm_tools_1 = require("../../config/llm-tools");
 const dotenv_1 = __importDefault(require("dotenv"));
@@ -55,6 +54,28 @@
 const anthropicMaxTokens = parseInt(process.env.ANTHROPIC_MAX_TOKENS || "8096", 10);
 const anthropicEnableTools = (process.env.ANTHROPIC_ENABLE_TOOLS || "true").toLowerCase() === "true";
 const anthropicEnableThinking = (process.env.ENABLE_THINKING || "false").toLowerCase() === "true";
+const anthropicContextWindow = parseInt(process.env.ANTHROPIC_CONTEXT_WINDOW || "32000", 10);
+// Claude 4.6 and later decide how much to think: they take an effort level
+// instead of a thinking budget, which most of them reject.
+const claudeVersion = anthropicModel.match(/^claude-[a-z]+-(\d+)(?:-(\d{1,2}))?(?!\d)/);
+const usesEffort = claudeVersion !== null &&
+    Number(claudeVersion[1]) * 100 + Number(claudeVersion[2] || 0) >= 406;
+const effortParams = usesEffort
+    ? { output_config: { effort: process.env.ANTHROPIC_EFFORT || "low" } }
+    : {};
+const thinkingParams = !anthropicEnableThinking
+    ? {}
+    : usesEffort
+        ? { thinking: { type: "adaptive", display: "summarized" } }
+        : {
+            thinking: {
+                type: "enabled",
+                budget_tokens: Math.floor(anthropicMaxTokens * 0.8),
+            },
+        };
+const refusalReply = process.env.ANTHROPIC_REFUSAL_REPLY || "Désolé, je ne peux pas répondre à ça.";
+const emptyReply = process.env.ANTHROPIC_EMPTY_REPLY ||
+    "Désolé, je n'ai pas réussi à répondre. Repose-moi la question.";
 const client = anthropicApiKey
     ? new sdk_1.default({ apiKey: anthropicApiKey, fetch: proxy_fetch_1.proxyFetch })
     : null;
@@ -72,6 +93,11 @@
         content: llm_config_1.systemPrompt,
     });
 };
+// Assistant content of the current turn, exactly as Claude returned it. Between
+// tool calls, thinking blocks must go back unchanged after an unchanged history,
+// so they are forgotten at the next question and when the history is compacted.
+const turnContent = new Map();
+let turnStart;
 /**
  * Convert internal Message[] to Anthropic API messages format.
  * - Extracts the system prompt (first system message).
@@ -102,10 +128,15 @@
             i = j - 1; // skip processed tool messages
             continue;
         }
+        const originalContent = turnContent.get(msg);
+        if (originalContent) {
+            result.push({ role: "assistant", content: originalContent });
+            continue;
+        }
         if (msg.role === "assistant" && msg.tool_calls && msg.tool_calls.length > 0) {
             // Assistant message has both text and tool_use blocks.
             const content = [];
-            if (msg.content) {
+            if (msg.content.trim()) {
                 content.push({ type: "text", text: msg.content });
             }
             for (const call of msg.tool_calls) {
@@ -131,7 +162,20 @@
             content: msg.content,
         });
     }
+    // A compacted history can start with an assistant message, which is refused.
+    if (result[0]?.role === "assistant") {
+        result.unshift({ role: "user", content: "[...]" });
+    }
     return result;
+};
+const parseToolInput = (name, json) => {
+    try {
+        return JSON.parse(json || "{}");
+    }
+    catch {
+        console.error(`Error parsing arguments for function ${name}:`, json);
+        return {};
+    }
 };
 /**
  * Convert internal LLMTool[] to Anthropic tool format.
@@ -157,15 +201,23 @@
         resetChatHistory();
     }
     (0, llm_config_1.updateLastMessageTime)();
+    if (toolCallRounds === 0) {
+        turnContent.clear();
+        turnStart = inputMessages[0];
+    }
     messages.push(...inputMessages);
+    const firstMessage = messages[1];
     await (0, context_window_1.compactMessagesForContextWindow)({
         provider: "anthropic",
         model: anthropicModel,
         messages,
         tools: anthropicEnableTools && canCallTools ? llm_tools_1.llmTools : undefined,
         outputReserveTokens: anthropicMaxTokens,
+        contextWindowResolver: async () => anthropicContextWindow,
         invokeFunctionCallback,
     });
+    if (messages[1] !== firstMessage)
+        turnContent.clear();
     let endResolve = () => { };
     const promise = new Promise((resolve) => {
         endResolve = resolve;
@@ -173,30 +225,49 @@
         fs.writeFileSync(path.join(dir_1.chatHistoryDir, chatHistoryFileName), JSON.stringify(messages, null, 2));
     });
     try {
-        // Extract system prompt (first system message wins)
-        const systemMsg = messages.find((m) => m.role === "system")?.content || llm_config_1.systemPrompt;
-        const anthropicMessages = toAnthropicMessages(messages);
-        const anthropicTools = anthropicEnableTools && canCallTools ? toAnthropicTools() : undefined;
-        const requestParams = {
-            model: anthropicModel,
-            max_tokens: anthropicMaxTokens,
-            system: systemMsg,
-            messages: anthropicMessages,
-            stream: true,
-            ...(anthropicTools && anthropicTools.length > 0
-                ? { tools: anthropicTools }
-                : {}),
-            ...(anthropicEnableThinking
-                ? {
-                    thinking: {
-                        type: "enabled",
-                        budget_tokens: Math.floor(anthropicMaxTokens * 0.8),
-                    },
-                }
-                : {}),
+        // System prompt, followed by the summary of a compacted history if any
+        const systemMsg = messages
+            .filter((m) => m.role === "system")
+            .map((m) => m.content)
+            .join("\n\n") || llm_config_1.systemPrompt;
+        // The last round keeps the tools and forbids their use: removing them would
+        // change the request that the thinking blocks are tied to.
+        const anthropicTools = anthropicEnableTools && (canCallTools || toolCallRounds > 0)
+            ? toAnthropicTools()
+            : [];
+        const createStream = () => {
+            const requestParams = {
+                model: anthropicModel,
+                max_tokens: anthropicMaxTokens,
+                system: systemMsg,
+                messages: toAnthropicMessages(messages),
+                stream: true,
+                ...(anthropicTools.length > 0 ? { tools: anthropicTools } : {}),
+                ...(anthropicTools.length > 0 && !canCallTools
+                    ? { tool_choice: { type: "none" } }
+                    : {}),
+                ...effortParams,
+                ...thinkingParams,
+            };
+            return client.messages.create(requestParams);
         };
-        const stream = await client.messages.create(requestParams);
+        const stream = await createStream().catch((error) => {
+            const thinkingRefused = error.status === 400 && /thinking|signature/i.test(error.message);
+            if (!thinkingRefused || turnContent.size === 0)
+                throw error;
+            console.log("[LLM] Thinking blocks refused, retrying without them.");
+            turnContent.clear();
+            return createStream();
+        });
         let partialAnswer = "";
+        let stopReason = "";
+        const content = [];
+        let currentText = { type: "text", text: "" };
+        let currentThinking = {
+            type: "thinking",
+            thinking: "",
+            signature: "",
+        };
         let currentToolUseId = "";
         let currentToolUseName = "";
         let currentToolInputJson = "";
@@ -212,15 +283,33 @@
                     currentToolUseName = event.content_block.name;
                     currentToolInputJson = "";
                 }
+                else if (event.content_block.type === "text") {
+                    currentText = { type: "text", text: "" };
+                    content.push(currentText);
+                }
+                else if (event.content_block.type === "thinking") {
+                    const { thinking, signature } = event.content_block;
+                    currentThinking = { type: "thinking", thinking, signature };
+                    content.push(currentThinking);
+                }
+                else if (event.content_block.type === "redacted_thinking") {
+                    content.push(event.content_block);
+                }
             }
             else if (event.type === "content_block_delta") {
                 const delta = event.delta;
                 if (delta.type === "text_delta") {
                     partialCallback(delta.text);
                     partialAnswer += delta.text;
+                    currentText.text += delta.text;
                 }
                 else if (delta.type === "thinking_delta") {
-                    partialThinkingCallback?.(delta.thinking);
+                    currentThinking.thinking += delta.thinking;
+                    if (delta.thinking)
+                        partialThinkingCallback?.(delta.thinking);
+                }
+                else if (delta.type === "signature_delta") {
+                    currentThinking.signature = delta.signature;
                 }
                 else if (delta.type === "input_json_delta") {
                     currentToolInputJson += delta.partial_json;
@@ -237,30 +326,49 @@
                             arguments: currentToolInputJson,
                         },
                     });
+                    content.push({
+                        type: "tool_use",
+                        id: currentToolUseId,
+                        name: currentToolUseName,
+                        input: parseToolInput(currentToolUseName, currentToolInputJson),
+                    });
                     currentToolUseName = "";
                     currentToolInputJson = "";
                 }
             }
-            else if (event.type === "message_stop") {
-                // Stream complete
-            }
-        }
-        // Push assistant message with tool_calls if any
-        messages.push({
-            role: "assistant",
-            content: partialAnswer,
-            tool_calls: canCallTools && toolCalls.length > 0 ? toolCalls : undefined,
-        });
-        if (canCallTools && !(0, lodash_1.isEmpty)(toolCalls)) {
+            else if (event.type === "message_delta") {
+                stopReason = event.delta.stop_reason || stopReason;
+            }
+        }
+        const runTools = canCallTools && stopReason === "tool_use" && toolCalls.length > 0;
+        if (stopReason === "refusal") {
+            // Forget the refused question, or the next ones would be refused too.
+            console.log("[LLM] Claude declined to answer.");
+            const start = turnStart ? messages.indexOf(turnStart) : -1;
+            if (start > 0)
+                messages.splice(start);
+            partialCallback(refusalReply);
+        }
+        else if (!runTools && !partialAnswer.trim()) {
+            console.log(`[LLM] Empty answer, stop_reason=${stopReason}`);
+            partialCallback(emptyReply);
+        }
+        else {
+            const assistantMessage = {
+                role: "assistant",
+                content: partialAnswer,
+                tool_calls: runTools ? toolCalls : undefined,
+            };
+            messages.push(assistantMessage);
+            if (runTools) {
+                // Blank text blocks are refused when they are sent back.
+                turnContent.set(assistantMessage, content.filter((block) => block.type !== "text" || block.text.trim()));
+            }
+        }
+        if (runTools) {
             const results = await Promise.all(toolCalls.map(async (call) => {
                 const { function: { arguments: argString, name }, id, } = call;
-                let args = {};
-                try {
-                    args = JSON.parse(argString || "{}");
-                }
-                catch {
-                    console.error(`Error parsing arguments for function ${name}:`, argString);
-                }
+                const args = parseToolInput(name || "", argString);
                 const func = llm_tools_1.llmFuncMap[name];
                 invokeFunctionCallback?.(name);
                 if (func) {
@@ -297,6 +405,7 @@
                     role: "assistant",
                     content: responseContent,
                 });
+                messages.push(...newMessages);
                 await (0, common_1.stimulateStreamResponse)({
                     content: responseContent,
                     partialCallback,
@@ -331,7 +440,8 @@
     try {
         const response = await client.messages.create({
             model: anthropicModel,
-            max_tokens: 512,
+            max_tokens: 2048,
+            ...effortParams,
             messages: [
                 {
                     role: "user",''',
    "src/cloud-api/anthropic/anthropic-llm.ts": r'''
@@ -2,7 +2,6 @@
 import * as fs from "fs";
 import * as path from "path";
 import moment from "moment";
-import { isEmpty } from "lodash";
 import {
   maxToolRounds,
   shouldResetChatHistory,
@@ -37,6 +36,36 @@
   (process.env.ANTHROPIC_ENABLE_TOOLS || "true").toLowerCase() === "true";
 const anthropicEnableThinking =
   (process.env.ENABLE_THINKING || "false").toLowerCase() === "true";
+const anthropicContextWindow = parseInt(
+  process.env.ANTHROPIC_CONTEXT_WINDOW || "32000",
+  10,
+);
+// Claude 4.6 and later decide how much to think: they take an effort level
+// instead of a thinking budget, which most of them reject.
+const claudeVersion = anthropicModel.match(
+  /^claude-[a-z]+-(\d+)(?:-(\d{1,2}))?(?!\d)/,
+);
+const usesEffort =
+  claudeVersion !== null &&
+  Number(claudeVersion[1]) * 100 + Number(claudeVersion[2] || 0) >= 406;
+const effortParams: Record<string, any> = usesEffort
+  ? { output_config: { effort: process.env.ANTHROPIC_EFFORT || "low" } }
+  : {};
+const thinkingParams: Record<string, any> = !anthropicEnableThinking
+  ? {}
+  : usesEffort
+    ? { thinking: { type: "adaptive", display: "summarized" } }
+    : {
+        thinking: {
+          type: "enabled",
+          budget_tokens: Math.floor(anthropicMaxTokens * 0.8),
+        },
+      };
+const refusalReply =
+  process.env.ANTHROPIC_REFUSAL_REPLY || "Désolé, je ne peux pas répondre à ça.";
+const emptyReply =
+  process.env.ANTHROPIC_EMPTY_REPLY ||
+  "Désolé, je n'ai pas réussi à répondre. Repose-moi la question.";
 
 const client = anthropicApiKey
   ? new Anthropic({ apiKey: anthropicApiKey, fetch: proxyFetch as any })
@@ -60,6 +89,12 @@
     content: systemPrompt,
   });
 };
+
+// Assistant content of the current turn, exactly as Claude returned it. Between
+// tool calls, thinking blocks must go back unchanged after an unchanged history,
+// so they are forgotten at the next question and when the history is compacted.
+const turnContent = new Map<Message, Anthropic.ContentBlockParam[]>();
+let turnStart: Message | undefined;
 
 /**
  * Convert internal Message[] to Anthropic API messages format.
@@ -97,10 +132,16 @@
       continue;
     }
 
+    const originalContent = turnContent.get(msg);
+    if (originalContent) {
+      result.push({ role: "assistant", content: originalContent });
+      continue;
+    }
+
     if (msg.role === "assistant" && msg.tool_calls && msg.tool_calls.length > 0) {
       // Assistant message has both text and tool_use blocks.
       const content: Anthropic.ContentBlockParam[] = [];
-      if (msg.content) {
+      if (msg.content.trim()) {
         content.push({ type: "text", text: msg.content });
       }
       for (const call of msg.tool_calls) {
@@ -127,7 +168,21 @@
     });
   }
 
+  // A compacted history can start with an assistant message, which is refused.
+  if (result[0]?.role === "assistant") {
+    result.unshift({ role: "user", content: "[...]" });
+  }
+
   return result;
+};
+
+const parseToolInput = (name: string, json: string): Record<string, any> => {
+  try {
+    return JSON.parse(json || "{}");
+  } catch {
+    console.error(`Error parsing arguments for function ${name}:`, json);
+    return {};
+  }
 };
 
 /**
@@ -162,15 +217,22 @@
     resetChatHistory();
   }
   updateLastMessageTime();
+  if (toolCallRounds === 0) {
+    turnContent.clear();
+    turnStart = inputMessages[0];
+  }
   messages.push(...inputMessages);
+  const firstMessage = messages[1];
   await compactMessagesForContextWindow({
     provider: "anthropic",
     model: anthropicModel,
     messages,
     tools: anthropicEnableTools && canCallTools ? llmTools : undefined,
     outputReserveTokens: anthropicMaxTokens,
+    contextWindowResolver: async () => anthropicContextWindow,
     invokeFunctionCallback,
   });
+  if (messages[1] !== firstMessage) turnContent.clear();
 
   let endResolve: () => void = () => {};
   const promise = new Promise<void>((resolve) => {
@@ -183,34 +245,54 @@
   });
 
   try {
-    // Extract system prompt (first system message wins)
+    // System prompt, followed by the summary of a compacted history if any
     const systemMsg =
-      messages.find((m) => m.role === "system")?.content || systemPrompt;
-    const anthropicMessages = toAnthropicMessages(messages);
-    const anthropicTools = anthropicEnableTools && canCallTools ? toAnthropicTools() : undefined;
-
-    const requestParams: Anthropic.MessageCreateParamsStreaming = {
-      model: anthropicModel,
-      max_tokens: anthropicMaxTokens,
-      system: systemMsg,
-      messages: anthropicMessages,
-      stream: true,
-      ...(anthropicTools && anthropicTools.length > 0
-        ? { tools: anthropicTools }
-        : {}),
-      ...(anthropicEnableThinking
-        ? {
-            thinking: {
-              type: "enabled" as const,
-              budget_tokens: Math.floor(anthropicMaxTokens * 0.8),
-            },
-          }
-        : {}),
+      messages
+        .filter((m) => m.role === "system")
+        .map((m) => m.content)
+        .join("\n\n") || systemPrompt;
+    // The last round keeps the tools and forbids their use: removing them would
+    // change the request that the thinking blocks are tied to.
+    const anthropicTools =
+      anthropicEnableTools && (canCallTools || toolCallRounds > 0)
+        ? toAnthropicTools()
+        : [];
+
+    const createStream = () => {
+      const requestParams: Anthropic.MessageCreateParamsStreaming = {
+        model: anthropicModel,
+        max_tokens: anthropicMaxTokens,
+        system: systemMsg,
+        messages: toAnthropicMessages(messages),
+        stream: true,
+        ...(anthropicTools.length > 0 ? { tools: anthropicTools } : {}),
+        ...(anthropicTools.length > 0 && !canCallTools
+          ? { tool_choice: { type: "none" as const } }
+          : {}),
+        ...effortParams,
+        ...thinkingParams,
+      };
+      return client.messages.create(requestParams);
     };
 
-    const stream = await client.messages.create(requestParams);
+    const stream = await createStream().catch((error: any) => {
+      const thinkingRefused =
+        error.status === 400 && /thinking|signature/i.test(error.message);
+      if (!thinkingRefused || turnContent.size === 0) throw error;
+      console.log("[LLM] Thinking blocks refused, retrying without them.");
+      turnContent.clear();
+      return createStream();
+    });
 
     let partialAnswer = "";
+    let stopReason = "";
+    const content: Anthropic.ContentBlockParam[] = [];
+    let currentText: Anthropic.TextBlockParam = { type: "text", text: "" };
+    let currentThinking: Anthropic.ThinkingBlockParam = {
+      type: "thinking",
+      thinking: "",
+      signature: "",
+    };
     let currentToolUseId = "";
     let currentToolUseName = "";
     let currentToolInputJson = "";
@@ -226,14 +308,27 @@
           currentToolUseId = (event.content_block as Anthropic.ToolUseBlock).id;
           currentToolUseName = (event.content_block as Anthropic.ToolUseBlock).name;
           currentToolInputJson = "";
+        } else if (event.content_block.type === "text") {
+          currentText = { type: "text", text: "" };
+          content.push(currentText);
+        } else if (event.content_block.type === "thinking") {
+          const { thinking, signature } = event.content_block;
+          currentThinking = { type: "thinking", thinking, signature };
+          content.push(currentThinking);
+        } else if (event.content_block.type === "redacted_thinking") {
+          content.push(event.content_block);
         }
       } else if (event.type === "content_block_delta") {
         const delta = event.delta;
         if (delta.type === "text_delta") {
           partialCallback(delta.text);
           partialAnswer += delta.text;
+          currentText.text += delta.text;
         } else if (delta.type === "thinking_delta") {
-          partialThinkingCallback?.(delta.thinking);
+          currentThinking.thinking += delta.thinking;
+          if (delta.thinking) partialThinkingCallback?.(delta.thinking);
+        } else if (delta.type === "signature_delta") {
+          currentThinking.signature = delta.signature;
         } else if (delta.type === "input_json_delta") {
           currentToolInputJson += delta.partial_json;
         }
@@ -248,37 +343,55 @@
               arguments: currentToolInputJson,
             },
           });
+          content.push({
+            type: "tool_use",
+            id: currentToolUseId,
+            name: currentToolUseName,
+            input: parseToolInput(currentToolUseName, currentToolInputJson),
+          });
           currentToolUseName = "";
           currentToolInputJson = "";
         }
-      } else if (event.type === "message_stop") {
-        // Stream complete
+      } else if (event.type === "message_delta") {
+        stopReason = event.delta.stop_reason || stopReason;
       }
     }
 
-    // Push assistant message with tool_calls if any
-    messages.push({
-      role: "assistant",
-      content: partialAnswer,
-      tool_calls: canCallTools && toolCalls.length > 0 ? toolCalls : undefined,
-    });
-
-    if (canCallTools && !isEmpty(toolCalls)) {
+    const runTools =
+      canCallTools && stopReason === "tool_use" && toolCalls.length > 0;
+    if (stopReason === "refusal") {
+      // Forget the refused question, or the next ones would be refused too.
+      console.log("[LLM] Claude declined to answer.");
+      const start = turnStart ? messages.indexOf(turnStart) : -1;
+      if (start > 0) messages.splice(start);
+      partialCallback(refusalReply);
+    } else if (!runTools && !partialAnswer.trim()) {
+      console.log(`[LLM] Empty answer, stop_reason=${stopReason}`);
+      partialCallback(emptyReply);
+    } else {
+      const assistantMessage: Message = {
+        role: "assistant",
+        content: partialAnswer,
+        tool_calls: runTools ? toolCalls : undefined,
+      };
+      messages.push(assistantMessage);
+      if (runTools) {
+        // Blank text blocks are refused when they are sent back.
+        turnContent.set(
+          assistantMessage,
+          content.filter((block) => block.type !== "text" || block.text.trim()),
+        );
+      }
+    }
+
+    if (runTools) {
       const results = await Promise.all(
         toolCalls.map(async (call: FunctionCall) => {
           const {
             function: { arguments: argString, name },
             id,
           } = call;
-          let args: Record<string, any> = {};
-          try {
-            args = JSON.parse(argString || "{}");
-          } catch {
-            console.error(
-              `Error parsing arguments for function ${name}:`,
-              argString,
-            );
-          }
+          const args = parseToolInput(name || "", argString);
           const func = llmFuncMap[name! as string];
           invokeFunctionCallback?.(name! as string);
           if (func) {
@@ -323,6 +436,7 @@
           role: "assistant",
           content: responseContent,
         });
+        messages.push(...newMessages);
         await stimulateStreamResponse({
           content: responseContent,
           partialCallback,
@@ -368,7 +482,8 @@
   try {
     const response = await client.messages.create({
       model: anthropicModel,
-      max_tokens: 512,
+      max_tokens: 2048,
+      ...effortParams,
       messages: [
         {
           role: "user",''',
}

def morceaux(diff):
    """Rend les couples (texte d'avant, texte d'après) d'un diff."""
    for bloc in diff.split("\n@@ ")[1:]:
        lignes = bloc.split("\n")[1:]
        yield ("\n".join(l[1:] for l in lignes if l[:1] != "+"),
               "\n".join(l[1:] for l in lignes if l[:1] != "-"))

resultats = []
for nom, diff in DIFFS.items():
    f = racine / nom
    if not f.exists():
        sys.exit(f"{nom} : introuvable. Rien n'a été modifié.")
    texte = f.read_text(encoding="utf-8")
    couples = list(morceaux(diff))
    if option == "--annuler":
        couples = [(apres, avant) for avant, apres in couples]
    if all(texte.count(apres) == 1 for _, apres in couples):
        resultats.append((f, nom, None))
        continue
    if not all(texte.count(avant) == 1 for avant, _ in couples):
        sys.exit(f"{nom} : VERSION DIFFÉRENTE, à me signaler. Rien n'a été modifié.")
    for avant, apres in couples:
        texte = texte.replace(avant, apres)
    resultats.append((f, nom, texte))
for f, nom, texte in resultats:
    if texte is None:
        print(f"{nom} : déjà en place")
        continue
    if option != "--annuler":
        shutil.copy2(f, f.with_name(f.name + ".avant-cerveau"))
    f.write_text(texte, encoding="utf-8")
    print(f"{nom} : {'remis à l’origine' if option == '--annuler' else 'corrigé'}")
