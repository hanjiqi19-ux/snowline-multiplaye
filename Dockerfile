FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY server.py tracks.py index.html ./
ENV PORT=8766
EXPOSE 8766
CMD ["python", "server.py"]
