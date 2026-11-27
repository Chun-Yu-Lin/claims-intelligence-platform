FROM node:24-slim AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
ARG VITE_GATEWAY_URL=http://localhost:8000
ARG VITE_REVIEWER_TOKEN=dev-reviewer-token
ENV VITE_GATEWAY_URL=$VITE_GATEWAY_URL VITE_REVIEWER_TOKEN=$VITE_REVIEWER_TOKEN
RUN npm run build

FROM node:24-slim
WORKDIR /app
COPY --from=build /app /app
EXPOSE 5173
CMD ["npx", "vite", "preview", "--host", "0.0.0.0", "--port", "5173"]
