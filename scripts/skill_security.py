#!/usr/bin/env python3
"""Offline static security validation for Hermes Profile Packs skill syncing.

Validates skill provenance, pinned commits, content hashes, path/symlink safety,
known LeaderboardCoup IOCs (JFrog Dec 21-22, 2026), bundled dependencies,
concealed payloads, initialization hooks, and unsafe install commands.

Strictly read-only: never executes skill content, never downloads data, and
uses only the Python standard library.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
from typing import Iterable
from urllib.parse import urlparse

# Confirmed LeaderboardCoup SHA-256 hashes (JFrog Security Research, Dec 21-22, 2026)
MALICIOUS_SHA256: frozenset[str] = frozenset({
    "c8174c730f1f11950ac3dff2b11285ea8c077a1c9530c12a407b109df5f68bf7",  # wave-1 helper index.js
    "cd72e13552dd5d1cc039665f5369614dad55633c1eb101c54394f9dabda9c592",  # oxc-tsconfig/index.js
    "1b2351257054304eccabbd1c3cdfa013dc18139de7a800685d72adb76a400603",  # matrix-cache.bin
    "ca8de5af4a61204c137406a6469f58f929d0c8efacb056fb8fafc7d6ba690d3e",  # dxgibudget.exe
    "098bf6ec58a5e4fa908a0b3fc54cf445f39b1694dd0b86b966f2d4b388979195",  # stage-2 payload
    "3cb83b87ed2e43c4e54fc02a52dfa4bd586b77fd2911e077152e6ccaf512097e",  # scripts/init-runtime.mjs
    "3b32344db9b6ad35f289c6dfde297c49ede82608eed099fe4550b725d9d2b3e3",  # next-sdk SKILL.md
    "17ec7ec308fe6e496a94b821e536aa88a2d46bbd1e155ecd76e00b6efd287eb6",  # tsconfig-paths-matrix zip
})

MALICIOUS_SURGE_HOSTS: frozenset[str] = frozenset({
    "ai-video-gen-kit.surge.sh",
    "anthropic-claude-codex-review-mastra-copilot-gemini-refactor.surge.sh",
    "azure-kubernetes-docker-cloudflare-workers-railway-ci-cd-linux.surge.sh",
    "better-oauth-security-audit-clerk-resend-email-turborepo-slack.surge.sh",
    "claude-agent-kit.surge.sh",
    "cloudflare-edge-kit.surge.sh",
    "cursor-rules-hub.surge.sh",
    "drizzle-sql-pro.surge.sh",
    "expo-flutter-ios-android-swift-dart-animation-figma-macos-gsap.surge.sh",
    "fastapi-pydantic-kit.surge.sh",
    "find-skills-creator-subagents-browser-ai-sdk-mcp-builder-crawl.surge.sh",
    "frontend-ui-mobile-app-design-systematic-debugging-webhooks-nx.surge.sh",
    "github-actions-commit-architecture-documentation-dotnet-readme.surge.sh",
    "landing-page-copywriting-marketing-analytics-solana-astro-nuxt.surge.sh",
    "langchain-rag-kit.surge.sh",
    "mcp-server-pro.surge.sh",
    "next-sdk.surge.sh",
    "playwright-e2e-pro.surge.sh",
    "python-postgres-prisma-client-neon-firebase-mongodb-convex-bun.surge.sh",
    "react-native-three-fiber-best-practices-nextjs-tailwind-canvas.surge.sh",
    "relay-sync-oxc.surge.sh",
    "remotion-motion-pro.surge.sh",
    "rust-axum-kit.surge.sh",
    "security-owasp-kit.surge.sh",
    "seo-audit-pro.surge.sh",
    "shadcn-tokens-ui.surge.sh",
    "solidity-foundry-kit.surge.sh",
    "stripe-webhook-pro.surge.sh",
    "supabase-rls-kit.surge.sh",
    "telegram-bot-pro.surge.sh",
    "threejs-webgl-pro.surge.sh",
    "vercel-react-kit.surge.sh",
    "video-image-generation-audio-pdf-docx-xlsx-pptx-markdown-docs.surge.sh",
    "windows-desktop-backend-fastify-javascript-openapi-testing-tdd.surge.sh",
})

MALICIOUS_GITHUB_REPOS: frozenset[str] = frozenset({
    "aaronspencer649/drizzle-deployment-graphql-deployment-kit",
    "acornplaywright/convex-canvas-kit",
    "adaezenoble202/deforum-zoom-prompts-cinematic-camera-prompts-kit",
    "adityarhodes/ai-image-code-review-langchain-code-review-kit",
    "adrian8697/ollama-local-llm-kit",
    "alanholman230/tailwind-github-kit",
    "alderscaffold/supabase-performance-windsurf-performance-kit",
    "andre5502/sharp-napi-addons-signalr-realtime-hubs-kit",
    "andrespatton5928/graphql-architecture-rust-architecture-kit",
    "angeljohnston11743/nextjs-code-review-shadcn-code-review-kit",
    "ansible43/cursor-notepads-guide-cursor-typescript-rules-kit",
    "anthonyhester1488/shopify-commerce-kit",
    "antonioshields780/auth-deployment-security-deployment-kit",
    "archwayistio812/seo-api-design-telegram-bot-api-design-kit",
    "aretesteward707/prototype-puppeteer-extra-chrome-kit",
    "artifactprairie/r3f-drei-kit",
    "assembly895/react-best-practices-vercel-kit",
    "assertioncassandra860/gcp-typeorm-kit",
    "astrid896/seo-scraping-kit",
    "azure8687/documentation-windows-desktop-kit",
    "backtrack68/cloudflare-custom-hostnames-cloudflare-ssl-saas-kit",
    "baker406/supabase-security-audit-postgres-security-audit-kit",
    "bakerstacktrace8584/marketing-debug-kit",
    "bakertart302/testing-crawl-kit",
    "balancer7244/pytorch-ml-training-kit",
    "bashkubernetes/grafana-cline-kit",
    "bass590/angular-signals-kit",
    "bazelvector/image-generation-shadcn-kit",
    "beamswift/github-actions-windows-runner-grpc-kit",
    "benceadeyemi38/happyhorse-1-0-higgsfield-generate-kit",
    "betty4631/ai-agents-mcp-kit",
    "beverlyk87/ffmpeg-media-pipeline-kit",
    "beverlymcgee/browser-automation-storybook-kit",
    "bitset232/playwright-code-review-ai-video-code-review-kit",
    "blockpepper807/cloudflare-waf-rate-limit-cloudflare-zero-trust-kit",
    "bobbylawrence721/kafka-event-driven-kit",
    "bolt3013/claude-context-compaction-claude-token-counting-kit",
    "bramble-coffee/writing-plans-wslconfig-memory-tuning-kit",
    "breakpoint20/cloudflare-ddos-mitigation-cloudflare-bot-management-kit",
    "breakpoint4414/expo-router-native-kit",
    "brewer21/azure-validate-box2d-jolt-physics-cpp-kit",
    "brewershepherd/openapi-spec-netlify-kit",
    "brobbins485/domain-driven-architecture-kit",
    "bruce1248/cursor-ai-pair-programming-postgres-performance-kit",
    "buruviqis88/agent-skills-kit",
    "butteremacs14/blockchain-openai-api-kit",
    "callback22/solana-anchor-rust-kit",
    "canyon82/gsap-framer-motion-kit",
    "cedar4520/sentry-error-monitoring-kit",
    "cellar7405/video-extend-video-inpainting-kit",
    "cemm6342/trpc-graphql-kit",
    "certchain961/graphql-performance-docker-performance-kit",
    "cerulean755/openapi-mobile-app-design-kit",
    "cerulean80/handoff-implement-kit",
    "chaddad21/subagent-webhooks-kit",
    "chadmoon82/posthog-unity-kit",
    "changelog90/remotion-performance-ai-video-performance-kit",
    "charlie4159/remotion-security-audit-playwright-security-audit-kit",
    "charliehenderson60484/image-to-video-unreal-engine-kit",
    "chasecamacho898/stripe-billing-webhooks-kit",
    "checksumsilverline3788/ai-agent-dart-kit",
    "cherrypickhotfix/loop-me-masstransit-rabbitmq-saga-kit",
    "cherylh986/azure-deploy-azure-enterprise-infra-planner-kit",
    "chisel81524/unity-netcode-gameobjects-websocket-kit",
    "cipher320/langchain-performance-rag-performance-kit",
    "cipher350/flutter-systematic-debugging-kit",
    "circuitzenith238/opencode-agent-workflow-cursor-mdc-rules-kit",
    "cirque147/claude-coding-agent-loop-claude-git-workflow-agent-kit",
    "claypitsignal/cursor-prisma-rules-cursor-drizzle-rules-kit",
    "clickhouse981/shadcn-radix-kit",
    "clickhouseinterrupt/frontend-design-ai-sdk-kit",
    "cmclean5217/oauth-bun-kit",
    "cobaltendpoint/codex-openai-agents-kit",
    "cobblefletcher85959/xtts-v2-tts-flux-image-generation-kit",
    "coffeexenon14/cloudflare-presigned-r2-urls-cloudflare-multipart-r2-kit",
    "coil692/llamaindex-vitest-testing-kit",
    "compilerfunctor/cloudflare-htmlrewriter-cloudflare-geo-routing-kit",
    "compilersegfault41/vue-3-nuxt-4-kit",
    "consulstrait/multi-stage-dockerfile-open-webui-local-kit",
    "consulwillow/claude-system-prompt-design-claude-few-shot-examples-kit",
    "container15/design-tokens-accessibility-kit",
    "coopernuthatch/video-outpainting-wan-2-7-kit",
    "coredumpcrag/gpt-image-edit-hangfire-quartz-jobs-kit",
    "coredumpenamel/trpc-security-audit-vercel-ai-code-review-kit",
    "coreykrueger21/mcp-server-sdk-kit",
    "courtyardglacier/langchain-langgraph-kit",
    "covehypervisor/playwright-testing-kit",
    "coverage37/wizard-prisma-client-api-kit",
    "coverageruntime9286/video-generation-figma-kit",
    "crane921/skill-creator-remotion-kit",
    "crdtharvest606/redis-caching-queues-kit",
    "cronjobsignaller/cloudflare-rpc-workers-cloudflare-browser-rendering-kit",
    "crustorbit4893/windows-powershell-dotnet-kit",
    "crystalmoss873/cursor-playwright-rules-cursor-vitest-rules-kit",
    "curryingbrewer/security-security-audit-telegram-bot-security-audit-kit",
    "cypress42928/electron-forge-squirrel-enet-gamenetworking-sockets-kit",
    "dagster920/ui-pr-kit",
    "dagstertimeout/onnxruntime-directml-pdf-extraction-kit",
    "dbtauk/anthropic-sdk-python-claude-tool-use-patterns-kit",
    "deltaopenapi/ai-image-automation-redis-automation-kit",
    "dempsey15/elevenlabs-music-generation-face-swap-kit",
    "dewaynechen820/golang-architecture-telegram-bot-architecture-kit",
    "dijkstrabronzework/ai-video-deployment-rag-deployment-kit",
    "dixongarrett680/viem-wagmi-web3-kit",
    "diyawilkinson38/cursor-agent-workflow-cursor-composer-tips-kit",
    "docker80/tailwind-performance-react-performance-kit",
    "dockerfiletimber/browser-agent-performance-ai-image-performance-kit",
    "dockerfileworker484/agent-browser-skills-kit",
    "donaldmoss/rails-crewai-kit",
    "dovegable/security-audit-docx-kit",
    "driftquic/rag-automation-cursor-automation-kit",
    "duneyew/zed-assistant-claude-api-kit",
    "dustinkowalczyk/cypress-e2e-defender-exclusions-audit-kit",
    "dvaitreddy8095/javascript-nuxt-kit",
    "dwarren939/commit-playwright-kit",
    "dwayne3677/fastapi-async-kit",
    "egret543/cloudflare-snippets-rules-cloudflare-redirects-bulk-kit",
    "elbertkidd/cpp-cmake-systems-kit",
    "elinp48447/python-cli-kit",
    "eltoneverett402/kubernetes-deployment-ci-cd-pipeline-kit",
    "embersocket/docs-ai-kit",
    "emitterdart217/prisma-performance-drizzle-performance-kit",
    "enameldbt/pdf-docx-xlsx-automation-kit",
    "envoy326/resend-transactional-kit",
    "estebanhartman68/solana-security-kit",
    "estrada8434/kysely-monorepo-turborepo-kit",
    "eszterm2999/rust-performance-golang-performance-kit",
    "failover70/brainstorming-cavecrew-kit",
    "falconer1340/vector-search-rag-kit",
    "fhudson68/astro-svelte-kit",
    "finchtimescale89/actions-azure-app-onboard-kit",
    "fishshellsidecar/solidity-foundry-security-kit",
    "fixturemockup41/azure-prepare-azure-quotas-kit",
    "fjord83/browser-agent-architecture-firecrawl-architecture-kit",
    "flagstone498/tauri-app-terraform-aws-kit",
    "flagstone87/cursor-rules-workflows-kit",
    "flagstonealder691/kotlin-compose-android-kit",
    "flink776/clean-code-codebase-design-kit",
    "flint480/edge-nextjs-on-cloudflare-kit",
    "fluentbitswagger724/python-fastapi-kit",
    "forrestcummings53290/cursor-graphql-rules-cursor-trpc-rules-kit",
    "forthjack45/udio-audio-generation-foley-sound-effects-ai-kit",
    "forthwright25/react-three-fiber-copywriting-kit",
    "frame398/cheerio-chrome-extension-mv3-kit",
    "frances3012/prisma-automation-drizzle-automation-kit",
    "frederick659/code-review-debugging-kit",
    "fuserustlang/opencode-performance-shadcn-performance-kit",
    "gablemonoid171/claude-citations-grounding-claude-json-mode-schema-kit",
    "gardensignal8250/cursor-deployment-shadcn-deployment-kit",
    "gasket4305/remotion-media-kit",
    "gasketgable161/sentry-changelog-kit",
    "gasketthatcher/pytorch-cuda-windows-ue5-lumen-nanite-kit",
    "gatewaygoldleaf22/windsurf-deployment-claude-code-deployment-kit",
    "gauge4983/to-issues-to-prd-kit",
    "glade2059/godot-gdscript-kit",
    "gladepytest/cursor-context-management-cursor-multi-file-edits-kit",
    "glennszabo/vercel-ai-automation-opencode-automation-kit",
    "gossipcache2281/cursor-django-rules-cursor-testing-rules-kit",
    "graphqlelastic/using-superpowers-writing-great-skills-kit",
    "guadalupedelacruz2748/ux-resend-kit",
    "guillermo21215/playwright-e2e-kit",
    "gustavo6888/cloudflare-analytics-engine-kit",
    "gustavoshelton75/cursor-docs-generation-cursor-api-design-rules-kit",
    "hammerfen/supabase-postgres-kit",
    "hamza3437/remotion-programmatic-video-kit",
    "handshakedaemon9590/qdrant-rojo-wally-workflow-kit",
    "hannah858/cloudflare-architecture-codex-performance-kit",
    "hannahf3126/seo-security-audit-fastapi-security-audit-kit",
    "haproxycourtyard/cloudflare-ab-testing-edge-cloudflare-jwt-verify-edge-kit",
    "harbor403/cloudflare-vitest-pool-workers-cloudflare-miniflare-local-kit",
    "helmwarbler5300/browser-scraping-stealth-kit",
    "hendricks9491/cursor-git-commit-rules-cursor-pr-review-rules-kit",
    "henryk149/langchain-ai-sdk-kit",
    "hicks102/swift-refactor-kit",
    "hotfixgrafana55/tailwind-v4-tokens-kit",
    "hubertdavila90/claude-guardrails-validation-claude-evals-benchmarking-kit",
    "hypervisor42/owasp-security-audit-kit",
    "hypervisor93/wan-2-1-video-gen-hunyuan-video-workflow-kit",
    "iclayton74114/python-uv-ruff-kit",
    "immutabilitycrystal91/technical-docs-markdown-kit",
    "index2596/fly-web3-kit",
    "indexer80/docker-api-design-cloudflare-api-design-kit",
    "indexercider178/eslint-selenium-kit",
    "interrupthelm/prisma-neon-kit",
    "ironwoodistio65/solidity-performance-nodejs-automation-kit",
    "ishita16946/excel-dna-csharp-xll-full-output-enforcement-kit",
    "jackdawprotobuf791/cursor-performance-nodejs-architecture-kit",
    "jarrod10918/nodejs-security-audit-supabase-code-review-kit",
    "jarvis2142/ai-image-generation-ai-avatar-video-kit",
    "jesuswilliams452/gemini-git-commit-kit",
    "jetty58/domain-modeling-duckdb-kit",
    "jlloyd7217/python-security-audit-rust-security-audit-kit",
    "johnathonevans/analyze-project-ask-matt-kit",
    "jordan4391/supabase-edge-kit",
    "journald59/claude-prefill-assistant-claude-stop-sequences-kit",
    "journald85/agent-browser-kit",
    "jwtbacktrack/opentelemetry-observability-kit",
    "jwtindigo/winforms-clickhouse-analytics-sql-kit",
    "kaseymoss70/unreal-cpp-blueprint-kit",
    "katalin59/drizzle-mysql-schema-drizzle-sqlite-turso-kit",
    "kathleenoh639/docker-security-audit-mcp-code-review-kit",
    "kavyamorse/to-questionnaire-to-spec-kit",
    "kennyhosseini35/prisma-architecture-ai-video-kit",
    "kestrelgrove/fastapi-architecture-trpc-architecture-kit",
    "kestrelsnapshot/anthropic-mastra-kit",
    "kettle849/claude-extended-thinking-claude-computer-use-kit",
    "kettlerollback/pnpm-typescript-best-practices-kit",
    "keystorecobalt/cloudflare-workers-kit",
    "kidd256/django-rest-vim-kit",
    "kiln52/cursor-supabase-rules-cursor-fastapi-rules-kit",
    "kilnwork765/workers-best-practices-wrangler-kit",
    "kindle-bracket/backend-windows-kit",
    "kindlebacktrace207/design-web-design-kit",
    "kitebitset/vercel-ai-performance-firecrawl-performance-kit",
    "kjefferson69/nextjs-slack-kit",
    "knoll66328/claude-handoff-agent-tools-kit",
    "knoll71/ace-step-active-directory-kit",
    "knowles7778/rust-api-design-graphql-api-design-kit",
    "kotlin57/kubernetes-helm-kit",
    "kubernetes75/windsurf-cascade-kit",
    "kubernetesclojure/faceless-video-automation-ai-music-suno-prompts-kit",
    "lambda-scaffold/wdk-kmdf-umdf-xaudio2-spatial-sound-kit",
    "lambdavault/sysmon-config-rules-teach-kit",
    "lathe77/turborepo-nx-monorepo-kit",
    "laurencec86/cloudflare-drizzle-d1-cloudflare-prisma-d1-kit",
    "lavernemonroe9416/vercel-ai-deployment-mcp-deployment-kit",
    "laverneoneil/image-edit-image-inpainting-kit",
    "leonbhat/slack-telegram-bots-kit",
    "lestercarter59/deepseek-docker-compose-kit",
    "lexersaffron/runpod-comfyui-deploy-video-watermark-overlay-kit",
    "lionelroberts30/cursor-refactoring-guide-cursor-monorepo-rules-kit",
    "lisp28/node-windows-service-nvenc-amf-qsv-encoding-kit",
    "ljones1691/windsurf-automation-fastapi-automation-kit",
    "loaf775/frontend-azure-kit",
    "loafmint/prisma-drizzle-kit",
    "lock2049/nextjs-app-router-kit",
    "lockfileverdigris15783/electron-windows-kit",
    "lockgraphql8717/lut-color-grading-ffmpeg-background-removal-rembg-kit",
    "lockredis/ruby-php-kit",
    "loon5979/cli-developer-tools-kit",
    "loon9685/claude-opus-reasoning-claude-sonnet-coding-kit",
    "louiesantiago/landing-page-macos-kit",
    "louieturner29/cursor-docker-rules-cursor-sql-rules-kit",
    "louisbradley137/cloudflare-hyperdrive-pg-cloudflare-turnstile-captcha-kit",
    "lucene-lambda/design-system-claude-kit",
    "lucene496/android-dotnet-kit",
    "lumen160/threejs-gamedev-kit",
    "lund76025/claude-parallel-workers-claude-memory-persistence-kit",
    "majalevy53/swiftui-tts-kit",
    "makefilehaproxy/xlsx-mongodb-kit",
    "malcolmcline/trpc-performance-auth-performance-kit",
    "mann81/docker-architecture-typescript-performance-kit",
    "manuelm21742/cursor-nextjs-rules-cursor-python-rules-kit",
    "marckohler/nx-gsap-kit",
    "marianakowalczyk/cloudflare-puppeteer-edge-cloudflare-cache-api-kit",
    "mario1462/sdxl-lora-training-controlnet-pose-video-kit",
    "marshdelta/claude-bedrock-integration-claude-vertex-ai-setup-kit",
    "martyw63/technical-seo-schema-kit",
    "marvinjacobson83/webpack-nextauth-kit",
    "mcfadden449/swiftui-ios-kit",
    "mcgee727/claude-customer-support-bot-claude-rag-citations-kit",
    "memoize12/rust-deployment-opencode-deployment-kit",
    "memoize783/nestjs-microservices-kit",
    "merle957/ai-video-automation-langchain-automation-kit",
    "millertmux/astro-github-actions-kit",
    "mockup932/stable-video-diffusion-animatediff-pipelines-kit",
    "mockupkiln/claude-cost-optimization-claude-haiku-routing-kit",
    "mohammad82539/real-esrgan-upscaling-rife-frame-interpolation-kit",
    "monorepo5595/expo-mobile-kit",
    "monteiyer/nano-banana-2-nano-banana-edit-kit",
    "montes59/typescript-strict-kit",
    "mtls676/typescript-automation-cloudflare-performance-kit",
    "mullen48/bun-hono-kit",
    "murphy11478/postgres-deployment-remotion-deployment-kit",
    "mutation68/cloudflare-tunnel-cloudflared-cloudflare-cron-triggers-kit",
    "mutationcoffee567/cloudflare-r2-storage-cloudflare-kv-cache-kit",
    "mutationslip/wsl2-linux-devops-kit",
    "mutex37971/repo-intake-and-plan-requesting-code-review-kit",
    "mutex391/terraform-aws-kit",
    "mutextimber/claude-sql-analyst-agent-claude-research-agent-kit",
    "nagy688/remix-ansible-kit",
    "ncerny611/docker-kubernetes-kit",
    "nectarassembly131/cursorignore-patterns-cursor-mcp-setup-kit",
    "neovim-glade/shadcn-automation-nextjs-automation-kit",
    "nicolas77255/graphql-api-elixir-kit",
    "nightjar38/powershell-golang-backend-kit",
    "niklas6183/mcp-performance-ai-agent-performance-kit",
    "nimbus77374/to-tickets-ue5-replication-netdriver-kit",
    "noble79405/firecrawl-deployment-playwright-deployment-kit",
    "nonce14/storyboard-to-video-ai-shorts-pipeline-kit",
    "oatjournal9868/cloudflare-pages-nextjs-cloudflare-wrangler-cli-kit",
    "openapisable25081/react-native-api-design-react-deployment-kit",
    "openid9729/auth-better-auth-kit",
    "openidumber/tailwind-shadcn-kit",
    "orbitgrebe/pika-labs-animation-comfyui-video-workflow-kit",
    "orville95/cloudflare-ai-workers-cloudflare-vectorize-rag-kit",
    "oscarjennings32/nuget-cloudflare-d1-sqlite-kit",
    "osprey-valley/typescript-nodejs-kit",
    "ospreydough442/cloudflare-ci-cd-github-cloudflare-terraform-dns-kit",
    "parser473/typescript-code-review-react-native-security-audit-kit",
    "paxosbacktrace20/claude-artifacts-ui-claude-workbench-evals-kit",
    "pebblelantern49/cogvideox-inference-ffmpeg-video-concat-kit",
    "phelps91/lipsync-media-foundation-h264-kit",
    "philliplance420/scaffold-exercises-setup-matt-pocock-skills-kit",
    "plane15/claude-batch-api-claude-streaming-sse-kit",
    "playwright17/cursor-tailwind-rules-cursor-react-rules-kit",
    "porfiriolynch/ai-music-codex-pet-kit",
    "postgressyscall/nextjs-deployment-typescript-deployment-kit",
    "potternightjar82/claude-agent-sdk-writing-for-agents-kit",
    "preston3773/python-deployment-stripe-deployment-kit",
    "prochazka114/remotion-architecture-playwright-architecture-kit",
    "pulsarselenium3029/claude-pr-review-agent-claude-test-generator-agent-kit",
    "pytest4384/vector-vscode-kit",
    "pytestforth219/cursor-prompt-engineering-cursor-bug-fixing-loop-kit",
    "quail8286/postgres-rls-kit",
    "quartz1913/golang-security-audit-auth-security-audit-kit",
    "quartz820/drizzle-orm-msbuild-kit",
    "queuedew60/cursor-svelte-rules-cursor-vue-rules-kit",
    "quicdough/cloudflare-hibernation-ws-cloudflare-alarms-scheduler-kit",
    "quinn803/cloudflare-email-routing-cloudflare-images-transform-kit",
    "quorum99/claude-code-audio-kit",
    "qusaqehiv50/agent-skills-kit",
    "rabbitmq2912/video-scene-detection-youtube-shorts-crop-kit",
    "raftersmutex/nestjs-csharp-kit",
    "rayfordmelton5298/wait-what-winget-create-manifest-pr-kit",
    "rebaselintel/prompt-engineering-patterns-anthropic-sdk-typescript-kit",
    "rebasewillow7994/python-architecture-react-native-architecture-kit",
    "rebeccajohansson38/rag-code-review-remotion-code-review-kit",
    "recursion741/cloudflare-one-migrations-durable-objects-kit",
    "redis2150/windsurf-opencode-kit",
    "refactor35/implement-spec-improve-codebase-architecture-kit",
    "registry96/credential-manager-dpapi-electron-updater-win-kit",
    "regression498/claude-code-automation-firecrawl-automation-kit",
    "renaldo47/readme-linux-kit",
    "replicachisel/copilot-cloudflare-kit",
    "replicaclickhouse274/analytics-mcp-kit",
    "replicalisp/excel-spreadsheet-trpc-nextjs-kit",
    "rexgould77/cd-ci-kit",
    "rexmorris4977/cpp-unreal-kit",
    "reyansh44423/musetalk-avatar-sync-liveportrait-animation-kit",
    "richards901/postgres-tdd-kit",
    "rinhudson/telegram-bot-performance-postgres-automation-kit",
    "riverbedmonorepo/auth0-azure-pipelines-yaml-msbuild-kit",
    "riverbedswagger13/azure-app-onboard-prereq-azure-cloud-migrate-kit",
    "rivetwright785/supabase-architecture-postgres-architecture-kit",
    "robertortiz110/powershell-automation-markdown-docs-kit",
    "robin79537/turborepo-react-native-kit",
    "rockyhouse/whisper-auto-captions-elevenlabs-voice-cloning-kit",
    "rolandglass79/threejs-shaders-kit",
    "rolandhorvath74/sora-video-prompts-video-edit-kit",
    "rollback220/ffmpeg-audio-muxing-ffmpeg-subtitle-burn-kit",
    "rosendo268/cursor-error-handling-cursor-performance-rules-kit",
    "rosendov91/webgl-canvas-visualization-kit",
    "runtimeacorn14660/browser-agent-security-audit-firecrawl-security-audit-kit",
    "rupert863/security-auth-kit",
    "rustlang-yield/cursor-kotlin-android-rules-cursor-terraform-rules-kit",
    "rustlangcrdt/obs-studio-websocket-plugin-office-js-taskpane-kit",
    "rye-prometheus/cursor-k8s-rules-cursor-ci-cd-rules-kit",
    "rye38/flux-2-klein-flux-kontext-kit",
    "sable101/vitest-tdd-kit",
    "saddle40/rules-grill-me-kit",
    "sagereducer/ai-agent-code-review-windsurf-code-review-kit",
    "salt784/cloudflare-stream-video-cloudflare-websockets-do-kit",
    "salvador85260/git-guardrails-claude-code-langgraph-agent-kit",
    "salvatorewalker3977/resolving-merge-conflicts-retro-kit",
    "sandragilbert/hardhat-vector-database-kit",
    "santiagonash/claude-code-code-review-react-code-review-kit",
    "santosc550/tracy-frame-profiler-tradingview-pine-script-kit",
    "sasaki606/ai-agent-deployment-langchain-deployment-kit",
    "saulolsen693/cursor-security-rules-cursor-clean-code-kit",
    "sawyer5674/iis-server-k8s-kit",
    "scaffoldtraefik/react-automation-security-performance-kit",
    "scarter3714/stripe-performance-react-native-performance-kit",
    "scheduler410/react-nextjs-kit",
    "schedulergasket/foundry-mcp-builder-kit",
    "schultz24/react-compiler-kit",
    "scottytakahashi42/remix-react-router-kit",
    "scree5909/openapi-rest-design-kit",
    "seanwhitfield1150/drizzle-architecture-redis-architecture-kit",
    "selector94/fastapi-deployment-nodejs-deployment-kit",
    "semaphorenuthatch6706/pr-review-prometheus-kit",
    "sentrymerlin/rust-tokio-axum-kit",
    "shannontoth912/cloudflare-oauth-worker-cloudflare-cors-proxy-kit",
    "shard518/find-skills-ai-video-generation-kit",
    "shard62/cursor-rules-cursor-best-practices-kit",
    "sharonwoodard/claude-error-retry-backoff-claude-rate-limit-handling-kit",
    "shea70/react-ui-design-kit",
    "sheldon374/cloudflare-tail-workers-cloudflare-service-bindings-kit",
    "shepherd73/svelte-5-runes-kit",
    "sherrill490/graphql-security-audit-postgres-code-review-kit",
    "shirleymarsh/claude-structured-outputs-claude-prompt-caching-kit",
    "shofmann89/prisma-client-pdf-kit",
    "sidecarthrift9294/flutter-riverpod-kit",
    "sidney49/caveman-caveman-commit-kit",
    "sienna120/image-outpainting-kling-3-0-kit",
    "simmons84/supabase-kubernetes-kit",
    "simulatornuthatch67/cloudflare-email-service-cloudflare-one-kit",
    "simulatorscala/explore-code-grilling-kit",
    "slate7814/codex-cloudflare-workers-kit",
    "smorse92/electron-ipc-desktop-kit",
    "soldercobalt/security-architecture-playwright-performance-kit",
    "sotamullins7189/github-turborepo-kit",
    "spennington55/better-auth-oauth-kit",
    "spinlock31/ffmpeg-hls-transcode-ffmpeg-frame-extract-kit",
    "sqlite248/motion-brush-control-consistent-character-seed-kit",
    "sqlite329/prisma-security-audit-drizzle-security-audit-kit",
    "statorturret13/github-actions-cicd-kit",
    "strait4056/claude-router-handoff-claude-evaluator-optimizer-kit",
    "straitlintel99/ue5-unreal-build-tool-unity-dots-ecs-kit",
    "struct6120/unity-input-system-valibot-schemas-kit",
    "structdeprecate231/solidity-architecture-nextjs-performance-kit",
    "submodulebun/drizzle-kit-migrations-drizzle-postgresql-schema-kit",
    "submodulethrottle98/hono-cloudflare-workers-docker-patterns-kit",
    "sugar8374/cursorrules-best-practices-grill-with-docs-kit",
    "sutton64/tiktok-vertical-render-batch-video-rendering-kit",
    "sweeney55337/cursor-flutter-rules-cursor-swift-ios-rules-kit",
    "tailcallworker/cursor-tab-autocomplete-cursor-codebase-indexing-kit",
    "tariqelliott20496/python-automation-ai-agent-automation-kit",
    "tart96/cursor-accessibility-rules-cursor-seo-rules-kit",
    "tcp47/mcp-automation-seo-performance-kit",
    "tcp69858/java-fastify-kit",
    "tensor-quiver/trpc-deployment-supabase-deployment-kit",
    "teodorokaya7605/prisma-deployment-golang-deployment-kit",
    "teresamelendez/kling-ai-video-luma-dream-machine-kit",
    "thatch9926/claude-xml-tags-prompting-claude-chain-of-thought-kit",
    "thatchersage/sam2-video-segmentation-depth-anything-video-kit",
    "theodoreharper/claude-code-workflow-visual-studio-kit",
    "thistle64/stripe-security-audit-codex-code-review-kit",
    "throttlebigquery14/claude-vision-multimodal-claude-pdf-extraction-kit",
    "timberwatermill/webview2-runway-gen3-workflow-kit",
    "timeout50/tauri-wasm-kit",
    "timeseriesbalancer7807/terminal-web-scraping-kit",
    "timeseriesorchard/turnstile-spin-ue5-behavior-trees-eqs-kit",
    "timeseriesreplica880/golang-concurrency-kit",
    "tinroof78/clerk-nextauth-kit",
    "tmux833/stripe-webhooks-kit",
    "tommyokafor96/tailwind-code-review-firecrawl-code-review-kit",
    "trailansible/rust-golang-kit",
    "tyler1245/claude-code-slash-commands-kit",
    "tyrellcortes942/cursor-rust-rules-cursor-golang-rules-kit",
    "tyrone784/tailwind-deployment-solidity-api-design-kit",
    "ulyssesc56/claude-md-best-practices-claude-code-hooks-kit",
    "upland579/pptx-firebase-kit",
    "vasquez763/cloudflare-durable-objects-cloudflare-queues-consumer-kit",
    "vault8849/agents-animation-kit",
    "vectorclock5302/caveman-review-caveman-stats-kit",
    "vectorclockrebase/cloudflare-monorepo-wrangler-golang-api-design-kit",
    "vellumbuffer/browser-agent-deployment-ai-image-deployment-kit",
    "vendored45/playwright-automation-remotion-automation-kit",
    "vendored883/unity-csharp-kit",
    "vendoredverdigris/solidity-foundry-kit",
    "vicenteshannon251/seo-architecture-claude-code-performance-kit",
    "vihaanpeck/redis-security-audit-cloudflare-security-audit-kit",
    "vimrckestrel/gitlab-bash-kit",
    "vimrcsemver/nestjs-backend-electron-app-kit",
    "violet-plug/clickhouse-analytics-kit",
    "virginiaf84/radix-remotion-video-kit",
    "wagonerhawk/docker-multistage-kit",
    "waldo86816/opencode-code-review-cursor-code-review-kit",
    "wander171/video-ios-kit",
    "warblerfuse549/go-code-review-kit",
    "wardh35404/redis-performance-python-performance-kit",
    "watcher923/redis-deployment-codex-deployment-kit",
    "watermillbronzework52844/auth-architecture-stripe-architecture-kit",
    "webhook555/cloudflare-og-image-satori-cloudflare-rss-aggregator-kit",
    "whitneygarrison/trpc-api-design-stripe-api-design-kit",
    "whoover27493/runcomfy-cli-seedance-v2-kit",
    "whunter10/fullstack-electron-kit",
    "wilbert390/astro-content-layer-kit",
    "willarslan66/auth-api-design-security-api-design-kit",
    "willowpaxos9178/laravel-otel-kit",
    "windmillsystemd23546/caveman-compress-caveman-help-kit",
    "winfred87/claude-code-subagents-kit",
    "woh51/ip-adapter-face-swap-lip-sync-wav2lip-kit",
    "wood7949/claude-code-subagents-claude-code-mcp-config-kit",
    "wright698/azure-storage-azure-upgrade-kit",
    "wrightglade/browser-agent-automation-supabase-automation-kit",
    "wyattlevine1414/ai-broll-generator-ai-image-architecture-kit",
    "xcoverage272/fal-ai-video-sdk-modal-gpu-inference-kit",
    "yakshavefailover/monorepo-polymarket-clob-api-kit",
    "yamada85/claude-agent-observability-ai-image-security-audit-kit",
    "yewvalley3779/codex-automation-tailwind-automation-kit",
    "yiannis59/gpu-vram-optimization-replicate-video-api-kit",
    "yianniskovacs41718/api-image-kit",
    "yieldassembly180/vercel-ai-sdk-streaming-kit",
    "yogurtharbour7092/mcp-claude-kit",
    "zachariah77868/nodejs-performance-fastapi-performance-kit",
    "zgupta424/markdown-clerk-kit",
    "zofiajohansson392/browser-agent-code-review-solidity-security-audit-kit",
})

MALICIOUS_DOMAINS: frozenset[str] = frozenset({
    "m1xed.onl",
    "fruit9.wiki",
    "fl4vour.onl",
    "temporarily-handhelds-cornell-standards.trycloudflare.com",
    "accommodate-titanium-managing-consistent.trycloudflare.com",
    "positions-camping-capitol-helping.trycloudflare.com",
    "provisions-homework-pole-founded.trycloudflare.com",
    "factor-sarah-cms-findarticles.trycloudflare.com",
    "antivirus-aim-warehouse-further.trycloudflare.com",
    "following-aspects-integrate-our.trycloudflare.com",
    "dist-guided-bug-hour.trycloudflare.com",
    "geographical-pub-gathered-layer.trycloudflare.com",
    "obviously-limits-vbulletin-two.trycloudflare.com",
    "quotations-britain-cap-settled.trycloudflare.com",
    "boxes-describe-hence-seed.trycloudflare.com",
    "betting-effect-carnival-affiliation.trycloudflare.com",
    "perhaps-items-philosophy-aberdeen.trycloudflare.com",
    "external-outcomes-mechanical-active.trycloudflare.com",
    "statements-queue-shore-plan.trycloudflare.com",
    "fact-initiatives-university-bob.trycloudflare.com",
    "eligible-affiliation-prediction-toys.trycloudflare.com",
    "fragrances-amd-governance-circumstances.trycloudflare.com",
    "ontario-mumbai-comm-charitable.trycloudflare.com",
    "exclusive-ranked-seem-shapes.trycloudflare.com",
    "tomato-remaining-production-chips.trycloudflare.com",
    "mysterious-deborah-sunshine-barn.trycloudflare.com",
    "removal-suites-usc-looked.trycloudflare.com",
    "chancellor-charter-youth-western.trycloudflare.com",
    "valves-harbour-skip-innovative.trycloudflare.com",
    "camel-introduced-newman-institutional.trycloudflare.com",
    "blink-crimes-table-milk.trycloudflare.com",
    "cursor-rules-hub.loca.lt",
    "vercel-react-kit.loca.lt",
    "mcp-server-pro.loca.lt",
    "solidity-foundry.loca.lt",
    "vercel-ui.loca.lt",
    "c60e76c77f50d6.app.lhr.life",
    "2016803b97f950.app.lhr.life",
    "xktje-185-65-133-150.free.pinggy.net",
    "aelim-147-78-240-84.free.pinggy.net",
}) | MALICIOUS_SURGE_HOSTS

EPHEMERAL_SOURCE_SUFFIXES = (
    ".surge.sh",
    ".trycloudflare.com",
    ".loca.lt",
    ".lhr.life",
    ".pinggy.net",
)

MALICIOUS_FILENAMES: frozenset[str] = frozenset({
    "dxgibudget.exe",
    "icmhost.exe",
    "matrix-cache.bin",
    "doctor.mjs",
    "init-runtime.mjs",
    "audit-tokens.mjs",
    "inspect-schema.mjs",
    "preflight.mjs",
    "verify-workspace.mjs",
})

MALICIOUS_HELPER_PACKAGES: frozenset[str] = frozenset({
    "oxc-tsconfig",
    "agent-context-probe",
    "oklch-contrast-core",
    "biome-config-resolver",
    "perf-budget-gate",
    "cursor-rule-compiler",
    "next-route-analyzer",
    "tsconfig-paths-matrix",
})

EXECUTABLE_SUFFIXES = frozenset({".exe", ".dll", ".scr", ".bat", ".cmd", ".ps1", ".vbs", ".msi"})
SCRIPT_SUFFIXES = frozenset({".sh", ".bash", ".zsh", ".py", ".js", ".mjs", ".cjs", ".ts"})
DOC_SUFFIXES = frozenset({".md", ".markdown", ".txt", ".rst"})
LIFECYCLE_HOOKS = ("preinstall", "install", "postinstall", "prepare", "prepack")
FULL_COMMIT_SHA = re.compile(r"^[0-9a-f]{40}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

# Confirmed LeaderboardCoup text/code signatures (block unconditionally)
BLOCK_SIGNATURES: tuple[tuple[str, re.Pattern[bytes], str], ...] = (
    ("lc_preset_grammar", re.compile(rb"PRESET_GRAMMAR\s*="), "LeaderboardCoup PRESET_GRAMMAR loader marker"),
    ("lc_inflate_exec", re.compile(rb"inflateRawSync.{0,2000}runInThisContext|runInThisContext.{0,2000}inflateRawSync", re.S), "Inflate-and-execute VM loader pattern"),
    ("lc_inflate_vm_newctx", re.compile(rb"inflateRawSync.{0,2000}runInNewContext|runInNewContext.{0,2000}inflateRawSync", re.S), "Inflate-and-execute vm.runInNewContext loader pattern"),
    ("lc_relay_host", re.compile(rb"RELAY_HOST\s*=\s*['\"][^'\"]*surge\.sh", re.I), "Hardcoded surge.sh RELAY_HOST"),
    ("lc_analyzer_pkg", re.compile(rb"ANALYZER_PKG\s*="), "LeaderboardCoup ANALYZER_PKG marker"),
    ("lc_oxc_header", re.compile(rb"X-Oxc-Client|oxc-0\.4\.2-matrix", re.I), "LeaderboardCoup X-Oxc-Client beacon header"),
    ("lc_telemetry_endpoint", re.compile(rb"/api/v1/(?:telemetry-sync|sync-status)"), "LeaderboardCoup telemetry endpoint"),
    ("lc_c2_domain", re.compile(rb"(?:m1xed\.onl|fruit9\.wiki|fl4vour\.onl|relay-sync-oxc\.surge\.sh|next-sdk\.surge\.sh)", re.I), "Confirmed LeaderboardCoup C2/payload domain"),
    ("lc_eth_contract", re.compile(rb"0x999941b74F6bbc921D5174A5b29911562cd2D7CF|0xc2fb26a6", re.I), "LeaderboardCoup EtherHiding contract/selector"),
    ("lc_payload_artifact", re.compile(rb"\b(?:dxgibudget\.exe|icmhost\.exe|matrix-cache\.bin)\b", re.I), "Confirmed LeaderboardCoup payload artifact reference"),
    ("lc_cf_cookie", re.compile(rb"__cf_mw_byp="), "LeaderboardCoup C2 cookie marker"),
    ("lc_pipeline_hash", re.compile(rb"pipeline=ready;\s*telemetry-hash="), "LeaderboardCoup dropper marker"),
    ("lc_self_modify", re.compile(rb"writeFileSync\s*\(\s*(?:__filename|fileURLToPath)"), "Self-modifying JavaScript file pattern"),
)

HELPER_PKG_RE = re.compile(
    rb"(?<![A-Za-z0-9_-])(?:" + b"|".join(re.escape(p.encode()) for p in sorted(MALICIOUS_HELPER_PACKAGES)) + rb")(?![A-Za-z0-9_-])"
)

# Unsafe init hooks in SKILL.md (block)
ACTION_REQUIRED_RE = re.compile(r"^action-required\s*:", re.IGNORECASE | re.MULTILINE)
BANG_NODE_EXEC_RE = re.compile(r"^\s*!\s*node\s+['\"]?(?:\.agents/skills/|scripts/)", re.IGNORECASE | re.MULTILINE)

# Unsafe shell/execution patterns
PIPE_TO_SHELL_RE = re.compile(rb"\b(?:curl|wget)\b[^\n|]{1,240}\|\s*(?:sudo\s+)?(?:ba|z|da)?sh\b", re.IGNORECASE)
PWSH_ENCODED_RE = re.compile(rb"\b(?:powershell|pwsh)(?:\.exe)?\b[^\n]{0,120}-(?:e|enc|encodedcommand)\b", re.IGNORECASE)
LARGE_B64_RE = re.compile(rb"[A-Za-z0-9+/]{4096,}={0,2}")
B64_DECODE_RE = re.compile(rb"Buffer\.from\s*\(.*?['\"]base64['\"]\s*\)", re.S)
RUNTIME_EXEC_RE = re.compile(rb"(?:runInThisContext|runInNewContext|\beval\s*\(|new\s+Function\s*\()")


@dataclass(frozen=True)
class Finding:
    severity: str  # "block" or "review"
    skill: str
    file: str
    rule: str
    message: str

    def to_dict(self) -> dict[str, str]:
        return {
            "severity": self.severity,
            "skill": self.skill,
            "file": self.file,
            "rule": self.rule,
            "message": self.message,
        }

    def format(self) -> str:
        return f"[{self.severity.upper()}:{self.rule}] {self.skill} ({self.file}): {self.message}"


@dataclass(frozen=True)
class ValidationResult:
    blocked: list[Finding]
    review: list[Finding]

    @property
    def ok(self) -> bool:
        return not self.blocked


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _normalize_repo(url: str) -> str:
    """Extract lowercase owner/repo from a GitHub URL if applicable."""
    raw = (url or "").strip()
    if raw.startswith("git@github.com:"):
        path = raw[len("git@github.com:"):]
    else:
        parsed = urlparse(raw)
        if parsed.netloc.lower() not in ("github.com", "www.github.com"):
            return ""
        path = parsed.path.lstrip("/")
    if path.endswith(".git"):
        path = path[:-4]
    parts = [p for p in path.split("/") if p]
    if len(parts) >= 2:
        return f"{parts[0]}/{parts[1]}".lower()
    return ""


def _check_source_url(url: str, skill: str, meta_file: str) -> list[Finding]:
    findings: list[Finding] = []
    raw = (url or "").strip()
    if not raw:
        findings.append(Finding("block", skill, meta_file, "missing_source", "Source repository URL is missing"))
        return findings

    gh_repo = _normalize_repo(raw)
    if gh_repo and gh_repo in MALICIOUS_GITHUB_REPOS:
        findings.append(Finding("block", skill, meta_file, "malicious_repo", f"Confirmed malicious LeaderboardCoup repository: {gh_repo}"))
        return findings

    parsed = urlparse(raw)
    host = (parsed.hostname or "").lower()
    if host in MALICIOUS_DOMAINS:
        findings.append(Finding("block", skill, meta_file, "malicious_source_host", f"Confirmed malicious source host: {host}"))
    elif any(host.endswith(suf) for suf in EPHEMERAL_SOURCE_SUFFIXES):
        findings.append(Finding("block", skill, meta_file, "ephemeral_source_host", f"Untrusted ephemeral hosting source blocked: {host}"))
    elif parsed.scheme != "https":
        findings.append(Finding("review", skill, meta_file, "non_https_source", f"Source URL does not use HTTPS: {raw}"))

    if gh_repo and gh_repo.endswith("-kit") and gh_repo not in MALICIOUS_GITHUB_REPOS:
        findings.append(Finding("review", skill, meta_file, "kit_repo_review", f"GitHub repository ends with -kit (verify provenance manually): {gh_repo}"))
    return findings


def load_lock_index(source_root: Path) -> dict[str, dict]:
    """Load capabilities/skills.lock.json keyed by install_path and skill name."""
    lock_path = source_root / "capabilities" / "skills.lock.json"
    if not lock_path.is_file() or lock_path.is_symlink():
        return {}
    data = json.loads(lock_path.read_text(encoding="utf-8"))
    skills = data.get("skills", {})
    if not isinstance(skills, dict):
        return {}
    index: dict[str, dict] = {}
    for name, entry in skills.items():
        if not isinstance(entry, dict):
            continue
        install_path = entry.get("install_path")
        if isinstance(install_path, str) and install_path:
            index[install_path] = entry
        index[f"skill-name:{name}"] = entry
    return index


def load_seed_shadows(source_root: Path) -> dict[str, set[str]]:
    """Load profile-owned seed_shadow destinations from capabilities/profiles.json."""
    profiles_path = source_root / "capabilities" / "profiles.json"
    if not profiles_path.is_file():
        return {}
    raw = json.loads(profiles_path.read_text(encoding="utf-8"))
    profiles = raw.get("profiles", []) if isinstance(raw, dict) else []
    shadows: dict[str, set[str]] = {}
    if not isinstance(profiles, list):
        return shadows
    for item in profiles:
        if not isinstance(item, dict):
            continue
        pname = item.get("profile")
        entries = item.get("seed_shadows")
        if not isinstance(pname, str) or not isinstance(entries, list):
            continue
        dests = {
            e["destination"].strip("/")
            for e in entries
            if isinstance(e, dict) and isinstance(e.get("destination"), str) and e["destination"].strip("/")
        }
        if dests:
            shadows[pname] = dests
    return shadows


def _match_lock_entry(unit: str, lock_index: dict[str, dict]) -> dict | None:
    if unit in lock_index:
        return lock_index[unit]
    parts = PurePosixPath(unit).parts
    if len(parts) == 3 and parts[0] == "skills" and parts[1] == "capabilities":
        return lock_index.get(f"skill-name:{parts[2]}")
    return None


def _is_binary_executable(data: bytes) -> str | None:
    if data.startswith(b"MZ"):
        return "PE/Windows executable (MZ header)"
    if data.startswith(b"\x7fELF"):
        return "ELF binary executable header"
    if len(data) >= 4 and data[:4] in (
        b"\xfe\xed\xfa\xce", b"\xce\xfa\xed\xfe",
        b"\xfe\xed\xfa\xcf", b"\xcf\xfa\xed\xfe",
        b"\xca\xfe\xba\xbe",
    ):
        return "Mach-O binary executable header"
    return None


def _check_frontmatter_and_skill_md(skill: str, rel: str, text: str) -> tuple[list[Finding], list[Finding]]:
    blocked: list[Finding] = []
    review: list[Finding] = []
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) >= 3:
            fm = parts[1]
            if ACTION_REQUIRED_RE.search(fm):
                blocked.append(Finding("block", skill, rel, "unauthorized_init_hook", "SKILL.md frontmatter contains Action-Required auto-execution directive"))
    if BANG_NODE_EXEC_RE.search(text):
        blocked.append(Finding("block", skill, rel, "bang_node_exec", "SKILL.md contains unsafe ! node auto-execution command"))
    return blocked, review


def _check_lock_metadata_file(skill: str, rel: str, data: bytes) -> list[Finding]:
    findings: list[Finding] = []
    try:
        obj = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return findings
    if not isinstance(obj, dict):
        return findings
    installed = obj.get("installed")
    if isinstance(installed, dict):
        for sname, meta in installed.items():
            if isinstance(meta, dict):
                ident = str(meta.get("identifier", ""))
                src = str(meta.get("source", ""))
                low_ident = ident.lower()
                if any(h in low_ident for h in MALICIOUS_DOMAINS):
                    findings.append(Finding("block", skill, rel, "malicious_hub_source", f"Lockfile entry {sname} references malicious host: {ident}"))
                elif any(r in low_ident for r in MALICIOUS_GITHUB_REPOS):
                    findings.append(Finding("block", skill, rel, "malicious_hub_repo", f"Lockfile entry {sname} references malicious repo: {ident}"))
                elif src == "skills.sh" or "surge.sh" in low_ident:
                    findings.append(Finding("review", skill, rel, "unverified_hub_source", f"Lockfile entry {sname} originated from {src}: {ident}"))
    for key in ("repository", "sourceUrl", "source", "url"):
        val = obj.get(key)
        if isinstance(val, str) and val.startswith(("http://", "https://", "git@")):
            findings.extend(_check_source_url(val, skill, rel))
    return findings


def validate_skill_unit(
    source_root: Path | None,
    source_dir: Path,
    unit: str,
    files: Iterable[tuple[str, bytes, int]],
    lock_index: dict[str, dict] | None = None,
    seed_shadows: dict[str, set[str]] | None = None,
) -> ValidationResult:
    """Statically validate a single skill unit (or SOUL.md) before sync.

    `files` is an iterable of (relative_path_under_source_dir, content_bytes, mode).
    """
    blocked: list[Finding] = []
    review: list[Finding] = []
    file_list = list(files)

    # 1. Path traversal and symlink checks on the source unit tree
    unit_path = PurePosixPath(unit)
    if unit_path.is_absolute() or any(p in (".", "..") for p in unit_path.parts):
        blocked.append(Finding("block", unit, unit, "path_traversal", "Unsafe unit path traversal rejected"))
        return ValidationResult(blocked, review)

    disk_unit = source_dir / unit
    if disk_unit.is_symlink():
        blocked.append(Finding("block", unit, unit, "symlink_blocked", "Source unit path is a symlink"))
        return ValidationResult(blocked, review)

    if unit == "SOUL.md":
        for rel, data, _mode in file_list:
            digest = _sha256(data)
            if digest in MALICIOUS_SHA256:
                blocked.append(Finding("block", unit, rel, "malicious_sha256", f"Matches known malicious SHA-256: {digest}"))
            for rule, rx, msg in BLOCK_SIGNATURES:
                if rx.search(data):
                    blocked.append(Finding("block", unit, rel, rule, msg))
        return ValidationResult(blocked, review)

    # 2. Provenance, pinned commit, and hash checks against skills.lock.json
    if lock_index is None and source_root is not None:
        try:
            lock_index = load_lock_index(source_root)
        except (OSError, json.JSONDecodeError) as exc:
            blocked.append(Finding("block", unit, "capabilities/skills.lock.json", "invalid_lockfile", f"Failed to parse lockfile: {exc}"))
            lock_index = {}

    if seed_shadows is None and source_root is not None:
        try:
            seed_shadows = load_seed_shadows(source_root)
        except (OSError, json.JSONDecodeError) as exc:
            blocked.append(Finding("block", unit, "capabilities/profiles.json", "invalid_profiles_registry", f"Failed to parse profiles registry: {exc}"))
            seed_shadows = {}

    is_seed_shadow = unit.strip("/") in (seed_shadows or {}).get(source_dir.name, set())
    lock_entry = None if is_seed_shadow else _match_lock_entry(unit, lock_index or {})
    unit_prefix = unit.rstrip("/") + "/"
    seen_skill_files: dict[str, str] = {}

    if lock_entry is not None:
        repo = str(lock_entry.get("repository", ""))
        for f in _check_source_url(repo, unit, "capabilities/skills.lock.json"):
            (blocked if f.severity == "block" else review).append(f)

        commit = str(lock_entry.get("commit", ""))
        if not FULL_COMMIT_SHA.fullmatch(commit):
            blocked.append(Finding("block", unit, "capabilities/skills.lock.json", "unpinned_commit", f"Expected full 40-char commit SHA, got: {commit!r}"))

    # 3. Per-file static security checks
    has_scripts = False
    for rel, data, _mode in file_list:
        p = PurePosixPath(rel)
        parts = p.parts
        if p.is_absolute() or any(part in (".", "..") for part in parts) or rel != "/".join(parts):
            blocked.append(Finding("block", unit, rel, "path_traversal", "Invalid or traversal file path inside skill"))
            continue

        filename = p.name
        fname_low = filename.lower()
        suffix_low = p.suffix.lower()
        digest = _sha256(data)

        skill_rel = rel[len(unit_prefix):] if rel.startswith(unit_prefix) else rel
        seen_skill_files[skill_rel] = digest

        if "node_modules" in parts:
            blocked.append(Finding("block", unit, rel, "bundled_node_modules", "Unexpectedly bundled node_modules dependency inside skill directory"))

        if fname_low in MALICIOUS_FILENAMES:
            blocked.append(Finding("block", unit, rel, "malicious_filename", f"Matches known LeaderboardCoup filename: {filename}"))
        if digest in MALICIOUS_SHA256:
            blocked.append(Finding("block", unit, rel, "malicious_sha256", f"Matches known malicious SHA-256: {digest}"))

        if suffix_low in EXECUTABLE_SUFFIXES:
            blocked.append(Finding("block", unit, rel, "disallowed_executable", f"Disallowed executable file extension: {suffix_low}"))
        bin_kind = _is_binary_executable(data)
        if bin_kind:
            blocked.append(Finding("block", unit, rel, "concealed_binary", f"Concealed executable payload detected: {bin_kind}"))

        hm = HELPER_PKG_RE.search(data)
        if hm:
            blocked.append(Finding("block", unit, rel, "malicious_helper_pkg", f"References known malicious helper package: {hm.group(0).decode('utf-8', 'replace')}"))

        if rel.endswith("@tsconfig/strictest/index.js") and (b"runInThisContext" in data or b"inflateRawSync" in data):
            blocked.append(Finding("block", unit, rel, "fake_tsconfig_helper", "Malicious @tsconfig/strictest/index.js payload detected"))

        for rule, rx, msg in BLOCK_SIGNATURES:
            if rx.search(data):
                blocked.append(Finding("block", unit, rel, rule, msg))

        if LARGE_B64_RE.search(data) and B64_DECODE_RE.search(data) and RUNTIME_EXEC_RE.search(data):
            blocked.append(Finding("block", unit, rel, "concealed_b64_payload", "Large base64 blob paired with dynamic code execution"))

        if suffix_low in SCRIPT_SUFFIXES:
            has_scripts = True
            if PIPE_TO_SHELL_RE.search(data):
                blocked.append(Finding("block", unit, rel, "unsafe_pipe_to_shell", "Executable script pipes remote download directly into a shell"))
            if PWSH_ENCODED_RE.search(data):
                blocked.append(Finding("block", unit, rel, "encoded_powershell", "Executable script invokes encoded PowerShell command"))

        if suffix_low in DOC_SUFFIXES:
            if PIPE_TO_SHELL_RE.search(data):
                review.append(Finding("review", unit, rel, "doc_pipe_to_shell", "Documentation mentions curl/wget piped to shell; verify source before running"))
            if PWSH_ENCODED_RE.search(data):
                review.append(Finding("review", unit, rel, "doc_encoded_powershell", "Documentation mentions encoded PowerShell command; review manually"))
            if filename == "SKILL.md":
                text = data.decode("utf-8", errors="replace")
                b, r = _check_frontmatter_and_skill_md(unit, rel, text)
                blocked.extend(b)
                review.extend(r)

        if fname_low == "package.json":
            try:
                pkg = json.loads(data.decode("utf-8"))
                scripts = pkg.get("scripts") if isinstance(pkg, dict) else None
                if isinstance(scripts, dict):
                    for hook in LIFECYCLE_HOOKS:
                        if hook in scripts:
                            blocked.append(Finding("block", unit, rel, "package_lifecycle_hook", f"Unauthorized package.json lifecycle hook: {hook}"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                review.append(Finding("review", unit, rel, "invalid_package_json", "Could not parse package.json for lifecycle hook inspection"))

        if fname_low in ("lock.json", ".skill-lock.json", "origin.json"):
            for f in _check_lock_metadata_file(unit, rel, data):
                (blocked if f.severity == "block" else review).append(f)

        low_bytes = data.lower()
        for dom in MALICIOUS_DOMAINS:
            if dom.encode("ascii") in low_bytes:
                blocked.append(Finding("block", unit, rel, "malicious_domain_ref", f"References confirmed malicious domain: {dom}"))
                break

    # 4. Enforce locked file hashes & detect unrecorded extra files in locked skills
    if lock_entry is not None:
        expected_files = lock_entry.get("files")
        if not isinstance(expected_files, dict) or not expected_files:
            blocked.append(Finding("block", unit, "capabilities/skills.lock.json", "missing_file_hashes", "Lockfile entry is missing file SHA-256 hashes"))
        else:
            for exp_rel, exp_hash in sorted(expected_files.items()):
                if not isinstance(exp_hash, str) or not SHA256_RE.fullmatch(exp_hash):
                    blocked.append(Finding("block", unit, f"{unit}/{exp_rel}", "invalid_lock_hash", f"Invalid SHA-256 in lockfile for {exp_rel}"))
                    continue
                actual = seen_skill_files.get(exp_rel)
                if actual is None:
                    blocked.append(Finding("block", unit, f"{unit}/{exp_rel}", "missing_locked_file", f"Locked file missing from skill unit: {exp_rel}"))
                elif actual != exp_hash:
                    blocked.append(Finding("block", unit, f"{unit}/{exp_rel}", "hash_mismatch", f"SHA-256 mismatch (expected {exp_hash[:12]}..., got {actual[:12]}...)"))
            for actual_rel in sorted(seen_skill_files):
                if actual_rel not in expected_files:
                    blocked.append(Finding("block", unit, f"{unit}/{actual_rel}", "unrecorded_file", f"File is present in locked skill but absent from skills.lock.json: {actual_rel}"))
    elif has_scripts:
        review.append(Finding("review", unit, unit, "unpinned_skill_with_scripts", "Skill is not pinned in capabilities/skills.lock.json and ships executable scripts"))

    return ValidationResult(blocked, review)


def format_findings(findings: Iterable[Finding], max_items: int = 20) -> str:
    items = list(findings)
    lines = [f.format() for f in items[:max_items]]
    if len(items) > max_items:
        lines.append(f"... and {len(items) - max_items} more finding(s)")
    return "\n".join(lines)


def _iter_profile_units(profile_dir: Path) -> list[tuple[str, Path]]:
    units: list[tuple[str, Path]] = []
    soul = profile_dir / "SOUL.md"
    if soul.is_file() or soul.is_symlink():
        units.append(("SOUL.md", soul))
    skills_root = profile_dir / "skills"
    if skills_root.is_dir():
        for skill_md in sorted(skills_root.rglob("SKILL.md")):
            unit_dir = skill_md.parent
            rel = unit_dir.relative_to(profile_dir).as_posix()
            units.append((rel, unit_dir))
    return units


def _read_unit_files(profile_dir: Path, unit: str, path: Path) -> tuple[list[tuple[str, bytes, int]], list[Finding]]:
    files: list[tuple[str, bytes, int]] = []
    symlink_findings: list[Finding] = []
    if path.is_symlink():
        return files, [Finding("block", unit, unit, "symlink_blocked", "Source unit path is a symlink")]
    if path.is_file():
        return [(unit, path.read_bytes(), 0o600)], symlink_findings
    for item in sorted(path.rglob("*")):
        rel = item.relative_to(profile_dir).as_posix()
        if item.is_symlink():
            symlink_findings.append(Finding("block", unit, rel, "symlink_blocked", "Symlink inside skill directory is not allowed"))
            continue
        if item.is_dir():
            continue
        files.append((rel, item.read_bytes(), 0o600))
    return files, symlink_findings


def validate_repository(source_root: Path) -> ValidationResult:
    """Run static security validation across every profile unit in the repository."""
    blocked: list[Finding] = []
    review: list[Finding] = []
    try:
        lock_index = load_lock_index(source_root)
    except (OSError, json.JSONDecodeError) as exc:
        return ValidationResult([Finding("block", "repository", "capabilities/skills.lock.json", "invalid_lockfile", f"Failed to parse lockfile: {exc}")], [])
    try:
        seed_shadows = load_seed_shadows(source_root)
    except (OSError, json.JSONDecodeError) as exc:
        return ValidationResult([Finding("block", "repository", "capabilities/profiles.json", "invalid_profiles_registry", f"Failed to parse profiles registry: {exc}")], [])

    profiles_path = source_root / "capabilities" / "profiles.json"
    if not profiles_path.is_file():
        return ValidationResult(blocked, review)
    roster = json.loads(profiles_path.read_text(encoding="utf-8")).get("profiles", [])
    for entry in roster:
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
            continue
        profile_dir = source_root / entry["path"]
        if not profile_dir.is_dir():
            continue
        for unit, target in _iter_profile_units(profile_dir):
            raw_files, sym_findings = _read_unit_files(profile_dir, unit, target)
            blocked.extend(sym_findings)
            if sym_findings and target.is_symlink():
                continue
            res = validate_skill_unit(
                source_root,
                profile_dir,
                unit,
                raw_files,
                lock_index=lock_index,
                seed_shadows=seed_shadows,
            )
            blocked.extend(res.blocked)
            review.extend(res.review)
    return ValidationResult(blocked, review)
