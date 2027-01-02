# Built by release/image.sh from the archives of a release, so the image has the same programs.
FROM --platform=$BUILDPLATFORM debian:trixie-slim@sha256:faa19aad47c2bab02ff384beff2e98af8a452d6a089015a639b502e123d48979 AS folders
RUN mkdir -m 700 /data
FROM debian:trixie-slim@sha256:faa19aad47c2bab02ff384beff2e98af8a452d6a089015a639b502e123d48979
ARG TARGETARCH
COPY $TARGETARCH/engine $TARGETARCH/server $TARGETARCH/dash $TARGETARCH/demo /usr/local/bin/
COPY $TARGETARCH/LICENSE $TARGETARCH/licenses /usr/share/doc/blood-analytics/
COPY --from=folders --chown=10001:10001 /data /data
USER 10001:10001
WORKDIR /data
VOLUME /data
EXPOSE 8123
# Others can reach it, so it only starts once the database has a key.
CMD ["server", "serve", "/data", "8123", "--listen", "0.0.0.0"]
