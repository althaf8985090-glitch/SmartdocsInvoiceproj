import { z } from "zod";

const healthSchema = z.object({
  status: z.literal("ok"),
  service: z.string(),
});

const readySchema = z.object({
  status: z.enum(["ok", "unavailable"]),
  database: z.enum(["ok", "unavailable"]),
});

export type HealthStatus = z.infer<typeof healthSchema>;
export type ReadyStatus = z.infer<typeof readySchema>;

/**
 * Read the API liveness payload.
 *
 * The browser calls the Vite origin. The dev server proxies `/api` to FastAPI
 * so this request does not need a cross-origin cookie.
 */
export async function fetchHealth(): Promise<HealthStatus> {
  return parseJson("/api/v1/health", healthSchema);
}

/**
 * Read whether the API can query MongoDB.
 *
 * A 503 is a valid readiness answer when the database is down. Other statuses
 * are treated as a failed check.
 */
export async function fetchReady(): Promise<ReadyStatus> {
  const response = await fetch("/api/v1/ready");
  if (response.status !== 200 && response.status !== 503) {
    throw new Error("The readiness check could not be read.");
  }
  return readySchema.parse(await response.json());
}

async function parseJson<T>(path: string, schema: z.ZodType<T>): Promise<T> {
  const response = await fetch(path);
  if (!response.ok) {
    throw new Error("The service check could not be read.");
  }
  return schema.parse(await response.json());
}
