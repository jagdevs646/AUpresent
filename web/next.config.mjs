const config = {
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

if (process.env.ROLLCALL_EXPORT === "1") {
  delete config.rewrites;
  config.output = "export";
}
export default config;
