FROM python:3.13-slim
RUN pip install --no-cache-dir --disable-pip-version-check sherpa-onnx==2.0.4 numpy==2.5.5 soundfile==0.14.0 num2words==0.5.14 && useradd -u 10001 friday
ADD modele.tar.bz2 /opt/
ENV MODELE=/opt/sherpa-onnx-supertonic-3-tts-int8-2026-05-11
WORKDIR /app
COPY --chmod=0644 serveur.py texte.py /app/
USER friday
CMD ["python", "-u", "serveur.py"]
