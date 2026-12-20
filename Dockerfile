# OpenPlatform application image.
# The jar is built beforehand with the Maven wrapper (./mvnw package), see docs/installation.md.
# Pinned base image for reproducible builds.
FROM eclipse-temurin:25.0.5.1_2-jre AS extract
WORKDIR /build
COPY org.openplatform.app/target/openplatform.jar app.jar
RUN java -Djarmode=tools -jar app.jar extract --layers --launcher --destination extracted

FROM eclipse-temurin:25.0.5.1_2-jre
LABEL org.opencontainers.image.title="OpenPlatform" \
      org.opencontainers.image.version="0.2.0-SNAPSHOT" \
      org.opencontainers.image.licenses="Apache-2.0"
RUN groupadd --system openplatform && useradd --system --gid openplatform --no-create-home openplatform
WORKDIR /app
COPY --from=extract /build/extracted/dependencies/ ./
COPY --from=extract /build/extracted/spring-boot-loader/ ./
COPY --from=extract /build/extracted/snapshot-dependencies/ ./
COPY --from=extract /build/extracted/application/ ./
USER openplatform
EXPOSE 8080
ENV JAVA_TOOL_OPTIONS="-XX:MaxRAMPercentage=75 -XX:+ExitOnOutOfMemoryError --enable-native-access=ALL-UNNAMED"
HEALTHCHECK --interval=5s --timeout=3s --start-period=60s --retries=30 \
  CMD bash -c 'exec 3<>/dev/tcp/127.0.0.1/8080 && printf "GET /actuator/health/readiness HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n" >&3 && head -n 1 <&3 | grep -q " 200 "'
ENTRYPOINT ["java", "org.springframework.boot.loader.launch.JarLauncher"]
