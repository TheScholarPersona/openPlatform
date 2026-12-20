FROM node:22-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
# Optional CA bundle for proxies (build context "certs", see docker/certs/README.md).
COPY --from=certs . /certs/
RUN if [ -f /certs/ca.crt ]; then export NODE_EXTRA_CA_CERTS=/certs/ca.crt; fi; npm ci --no-audit --no-fund

FROM node:22-alpine AS build
WORKDIR /app
# Rewrites and NEXT_PUBLIC_* values are fixed at build time in Next.js.
ARG API_INTERNAL_URL=http://api:8000
ARG NEXT_PUBLIC_WS_BASE=
ENV NEXT_TELEMETRY_DISABLED=1 API_INTERNAL_URL=$API_INTERNAL_URL NEXT_PUBLIC_WS_BASE=$NEXT_PUBLIC_WS_BASE
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN npm run build

FROM node:22-alpine
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
COPY --from=build /app/.next/standalone ./
COPY --from=build /app/.next/static ./.next/static
COPY --from=build /app/public ./public
USER node
EXPOSE 3000
CMD ["node", "server.js"]
