import { DurableObject } from "cloudflare:workers";

const FORWARDED_ENV_KEYS = [
  "APP_ENV",
  "CORS_ORIGINS",
  "FRONTEND_URL",
  "DATABASE_URL",
  "GITHUB_CLIENT_ID",
  "GITHUB_CLIENT_SECRET",
  "GITHUB_OAUTH_REDIRECT_URI",
  "AUTH_SECRET",
  "GITHUB_TOKEN",
  "GROQ_API_KEY",
  "LLM_API_KEY",
  "LLM_BASE_URL",
  "LLM_MODEL",
  "MAX_REPO_FILES",
  "MAX_FILE_BYTES",
  "MAX_REPO_BYTES",
  "CLONE_TIMEOUT_SECONDS",
] as const;

type ForwardedEnvKey = (typeof FORWARDED_ENV_KEYS)[number];

interface Env extends Partial<Record<ForwardedEnvKey, string>> {
  API_CONTAINER: DurableObjectNamespace<ApiContainer>;
}

/** Routes every API request to one named FastAPI container instance. */
export class ApiContainer extends DurableObject<Env> {
  private starting?: Promise<void>;

  async fetch(request: Request): Promise<Response> {
    this.starting ??= this.startContainer().finally(() => { this.starting = undefined; });
    await this.starting;
    const url = new URL(request.url);
    url.protocol = "http:";
    url.host = "container";
    const forwarded = new Request(url, request);
    forwarded.headers.delete("host");
    return this.ctx.container!.getTcpPort(8000).fetch(forwarded);
  }

  private buildContainerEnv(): Record<string, string> {
    const out: Record<string, string> = {};
    for (const key of FORWARDED_ENV_KEYS) {
      const value = this.env[key];
      if (typeof value === "string" && value.length > 0) {
        out[key] = value;
      }
    }
    return out;
  }

  private async startContainer(): Promise<void> {
    const container = this.ctx.container!;
    if (!container.running) {
      container.start({
        image: container.images.base,
        instance: "lite",
        enableInternet: true,
        env: this.buildContainerEnv(),
      });
    }
    await container.setInactivityTimeout(5 * 60 * 1000);
    const port = container.getTcpPort(8000);
    for (let attempt = 0; attempt < 100; attempt++) {
      try {
        const response = await port.fetch("http://container/health", { signal: AbortSignal.timeout(1000) });
        await response.body?.cancel();
        if (response.ok) return;
      } catch { /* Container is still starting. */ }
      await new Promise((resolve) => setTimeout(resolve, 200));
    }
    throw new Error("FastAPI container did not become ready on port 8000");
  }
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const id = env.API_CONTAINER.idFromName("codegraph-api");
    return env.API_CONTAINER.get(id).fetch(request);
  },
};
