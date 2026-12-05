# ClaimPilot frontend: build the bundle with Node, serve it with nginx.
# Build context: frontend/.

# ---- Stage 1: build ----
FROM node:22.23.5-slim AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# Empty: the bundle calls /api on its own origin and nginx forwards it (no CORS).
ARG VITE_API_BASE_URL=""
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL
RUN npm run build

# ---- Stage 2: serve ----
# Only the built static files reach this image; Node and node_modules do not.
FROM nginx:1.31.10-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
    CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1/"]
