FROM node:22-slim AS build
WORKDIR /app
COPY package.json package-lock.json ./
# Skip Playwright's browser download: it is only needed for `make screenshots`.
ENV PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

FROM caddy:2-alpine
COPY Caddyfile /etc/caddy/Caddyfile
COPY --from=build /app/dist /srv
