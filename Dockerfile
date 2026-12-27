FROM python:3.11-slim

# Bleak dialogue en D-Bus avec le BlueZ de l'hôte : rien à installer côté système
RUN pip install --no-cache-dir --root-user-action=ignore bleak==3.1.0

ENV PYTHONUNBUFFERED=1
WORKDIR /app
COPY lego_hub/ lego_hub/
COPY car/ car/
COPY tools/ tools/

CMD ["python", "-m", "tools.info"]
