// Vercel builds Next.js deployments itself. Keep standalone output for Docker.
export default process.env.VERCEL ? {} : { output: "standalone" };
