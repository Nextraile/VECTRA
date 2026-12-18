# syntax=docker/dockerfile:1

# --- Build stage: compile the Vite SPA ---
FROM node:20-alpine AS build

WORKDIR /app

# Install dependencies first so this layer is cached while sources change.
COPY package.json package-lock.json ./
RUN npm ci

COPY . .

# Same-origin deployment: the SPA calls /api on its own origin and nginx
# proxies that to the backend service, so the API base URL is intentionally
# empty (no hardcoded host, no CORS).
RUN VITE_API_BASE_URL="" npm run build

# --- Runtime stage: serve the static bundle with nginx ---
FROM nginx:alpine

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
