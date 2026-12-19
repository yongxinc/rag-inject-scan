# 只供本機與 CI 示範，不發布
FROM python:3.13.18-alpine3.25@sha256:2dafa4c95926379dcc636436837cce19e084c7c42cf65f141e011529febca06e
WORKDIR /app
COPY app.py ./
ENV HOST=0.0.0.0 PORT=8080
EXPOSE 8080
USER 10001:10001
CMD ["python", "app.py"]
