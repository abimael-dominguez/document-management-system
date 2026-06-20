import type { Config } from "tailwindcss";

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        bindex: {
          navy: "#072146",
          core: "#004481",
          logo: "#001391",
          action: "#1464A5",
          sky: "#48AEF3",
          aqua: "#2DCCCD",
          ink: "#121212",
          muted: "#767676",
          grayText: "#767676",
          line: "#E9E9E9",
          border: "#E9E9E9",
          surface: "#F4F4F4",
          light: "#F4F4F4",
          correct: "#2D8650",
          incorrect: "#D13438",
        },
      },
      boxShadow: {
        command: "0 12px 28px rgba(7, 33, 70, 0.08)",
        panel: "0 10px 24px rgba(7, 33, 70, 0.07)",
      },
      fontFamily: {
        sans: ["Benton Sans", "Sora", "Inter", "ui-sans-serif", "system-ui", "sans-serif"],
      },
    },
  },
  plugins: [],
} satisfies Config;
