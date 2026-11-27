FROM node:22-slim AS build

WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts
COPY tsconfig.json tsconfig.build.json ./
COPY src ./src
RUN npm run build

FROM node:22-slim

WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --omit=dev
COPY --from=build /app/dist ./dist

# 骨架默认 faux 模式，无需真实模型/网络；生产可改用 real 并挂载 models.json
ENV PI_PROVIDER=faux

# 非 root 运行（RF-037）：node 镜像自带 uid 1000 的 node 用户。
RUN mkdir -p /app/.pi-agent && chown -R node:node /app
USER node

EXPOSE 8300

CMD ["node", "dist/server.js"]
