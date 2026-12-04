FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

# Baza shu papkada saqlanadi: platformada uni doimiy disk (volume) qilib ulang
ENV DB_PATH=/app/data/bot.db
VOLUME /app/data

CMD ["python", "bot.py"]
