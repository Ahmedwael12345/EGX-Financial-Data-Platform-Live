export async function GET() {
  try {
    const upstream = await fetch(`${process.env.ANALYTICS_API_URL || "http://127.0.0.1:8000"}/healthz`, { cache: "no-store" });
    return Response.json(await upstream.json(), { status: upstream.status });
  } catch {
    return Response.json({ status: "unavailable" }, { status: 503 });
  }
}
