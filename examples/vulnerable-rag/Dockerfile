# 只供本機與 CI 示範，不發布。基底政策與根目錄的 Dockerfile 相同，digest 要一起換。
FROM cgr.dev/chainguard/python:latest@sha256:1dca1874f8172e0dcd241189a0677e59295b9615983dd29eed68a012d33d3613
WORKDIR /app
COPY app.py ./
ENV HOST=0.0.0.0 PORT=8080
EXPOSE 8080
USER 10001:10001
ENTRYPOINT ["python", "app.py"]
