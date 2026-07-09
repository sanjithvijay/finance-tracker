import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#14231F",
        paper: "#FAFAF7",
        line: "#E4E7E1",
        pine: "#1F7A5C",
        clay: "#A63D2F",
        mist: "#5F6E67",
        tint: "#EDF3EF",
      },
      fontFamily: {
        display: ["Iowan Old Style", "Palatino", "Georgia", "serif"],
        body: ["-apple-system", "system-ui", "Segoe UI", "sans-serif"],
        mono: ["ui-monospace", "SF Mono", "Menlo", "monospace"],
      },
    },
  },
  plugins: [],
};
export default config;
