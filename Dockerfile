FROM debian:bookworm-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    bash \
    cowsay \
    fortune-mod \
    fortunes-min \
    netcat-openbsd \
    && rm -rf /var/lib/apt/lists/*

ENV PATH="/usr/games:${PATH}"

WORKDIR /app

RUN chown 10001:10001 /app

COPY --chown=10001:10001 wisecow.sh .

USER 10001:10001

EXPOSE 4499

CMD ["bash", "wisecow.sh"]
