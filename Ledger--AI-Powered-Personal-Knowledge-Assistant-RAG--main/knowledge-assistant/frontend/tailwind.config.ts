/** @type {import('tailwindcss').Config} */
module.exports = {
  darkMode: "class",
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        // "Archive ledger" palette — deliberately not the cream/terracotta
        // or near-black/acid-green defaults. Paper + ink + brass stamp.
        paper: {
          DEFAULT: "#F6F5F1",
          dim: "#EDEBE4",
        },
        ink: {
          DEFAULT: "#1C1B18",
          soft: "#4A473F",
          faint: "#8A8578",
        },
        brass: {
          DEFAULT: "#B8862E",
          dark: "#8F6821",
          light: "#D9A94F",
        },
        teal: {
          DEFAULT: "#2F5D55",
          light: "#DCEAE6",
        },
        rust: {
          DEFAULT: "#A8442F",
          light: "#F3DFDA",
        },
        dark: {
          bg: "#131310",
          surface: "#1C1B17",
          border: "#2E2C26",
        },
      },
      fontFamily: {
        display: ["var(--font-fraunces)", "Georgia", "serif"],
        sans: ["var(--font-inter)", "system-ui", "sans-serif"],
        mono: ["var(--font-plex-mono)", "ui-monospace", "monospace"],
      },
      borderRadius: {
        card: "6px",
      },
      boxShadow: {
        drawer: "-8px 0 24px -8px rgba(28, 27, 24, 0.15)",
      },
      keyframes: {
        "slide-in": {
          "0%": { transform: "translateX(100%)", opacity: "0" },
          "100%": { transform: "translateX(0)", opacity: "1" },
        },
        "fade-in": {
          "0%": { opacity: "0" },
          "100%": { opacity: "1" },
        },
      },
      animation: {
        "slide-in": "slide-in 0.2s ease-out",
        "fade-in": "fade-in 0.15s ease-out",
      },
    },
  },
  plugins: [],
};
