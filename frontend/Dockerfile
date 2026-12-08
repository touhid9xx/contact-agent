# Frontend image. NEXT_PUBLIC_* values are inlined at build time, so the
# API base must be a browser-reachable URL (host-mapped backend port),
# NOT the compose service name.
FROM node:22-alpine

RUN corepack enable && corepack prepare pnpm@12.8.1 --activate

WORKDIR /app

COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile

COPY . .

ARG NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
ENV NEXT_PUBLIC_API_BASE_URL=$NEXT_PUBLIC_API_BASE_URL

RUN pnpm run build

EXPOSE 3000

CMD ["pnpm", "exec", "next", "start", "-p", "3000"]
