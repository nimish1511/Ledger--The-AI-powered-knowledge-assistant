/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "standalone", // required for the slim multi-stage Dockerfile
  reactStrictMode: true,
  eslint: { ignoreDuringBuilds: false },
};

module.exports = nextConfig;
