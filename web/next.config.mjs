export default {
  devIndicators: false,
  experimental: { cpus: 2 },
  async rewrites() {
    return [
      { source: "/login", destination: "/" },
      { source: "/welcome", destination: "/" },
      {
        source: "/api/:path*",
        destination:
          (process.env.API_ORIGIN || "http://127.0.0.1:8100") + "/api/:path*",
      },
    ];
  },
};
