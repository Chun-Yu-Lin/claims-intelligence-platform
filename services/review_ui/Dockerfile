FROM node:24-slim AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# Same-origin API calls: nginx proxies /api to the gateway.
ENV VITE_GATEWAY_URL="" VITE_REVIEWER_TOKEN=dev-reviewer-token
RUN npm run build

FROM nginx:1.27-alpine
ENV GATEWAY_UPSTREAM=http://gateway:8000
COPY nginx.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
