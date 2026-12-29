# Un des fichiers du modèle n'est lisible que par root dans l'archive : on ouvre la lecture ici.
FROM python:3.13-slim AS modele
ADD modele.tar.bz2 /opt/
RUN chmod -R a+rX /opt

FROM python:3.13-slim
RUN pip install --no-cache-dir --disable-pip-version-check sherpa-onnx==2.0.4 numpy==2.5.5 && useradd -u 10001 friday
COPY --from=modele /opt/ /opt/
ENV MALLOC_ARENA_MAX=1 MODELE=/opt/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8
WORKDIR /app
COPY --chmod=0644 serveur.py /app/
USER friday
CMD ["python", "-u", "serveur.py"]
