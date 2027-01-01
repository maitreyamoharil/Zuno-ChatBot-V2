FROM node:24-bookworm-slim AS build

WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --include=dev

COPY index.html vite.config.js jsconfig.json components.json ./
COPY src/ ./src/
COPY public/ ./public/

# Browser requests use the same origin as the frontend.
ENV VITE_API_ORIGIN=""
RUN npm run build

FROM nginx:stable-alpine

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist/ /usr/share/nginx/html/

EXPOSE 80
