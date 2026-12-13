import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./e2e",
  timeout: 30000,
  use: {
    baseURL: process.env.BASE_URL || "http://127.0.0.1:8000",
    channel: process.env.BROWSER_CHANNEL || undefined,
    permissions: ["geolocation"],
    geolocation: { latitude: 37.54, longitude: 127 },
  },
  projects: [
    { name: "PC", use: { viewport: { width: 1360, height: 900 } } },
    { name: "mobile", use: { viewport: { width: 390, height: 844 } } },
  ],
});
