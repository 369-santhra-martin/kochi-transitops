FROM python:3.12-slim
WORKDIR /app
COPY . .
ENV HOST=0.0.0.0 PORT=8080 PYTHONDONTWRITEBYTECODE=1
RUN useradd --create-home --uid 10001 demo
USER demo
EXPOSE 8080
CMD ["python","demo_ui.py"]
