FROM python:3.11-slim

# Bleak dialogue en D-Bus avec le BlueZ de l'hôte : rien à installer côté système
RUN pip install --no-cache-dir --root-user-action=ignore bleak==3.1.0

ENV PYTHONUNBUFFERED=1
WORKDIR /app
COPY hub.py ports.py motors.py ./

CMD ["python", "hub.py"]
