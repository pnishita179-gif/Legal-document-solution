/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui", "sans-serif"],
        display: ["'Plus Jakarta Sans'", "Inter", "ui-sans-serif", "system-ui", "sans-serif"],
      },
      colors: {
        primary: { DEFAULT: "#14548F", hover: "#0F4373", soft: "#EAF1F8", fg: "#FFFFFF" },
        gold: { DEFAULT: "#2BB3A3", soft: "#E3F4F1" },
        sidebar: { DEFAULT: "#0F2136", hover: "#172D47", muted: "#8DA0B6", active: "#1D3654" },
        page: "#F3F5F8",
        border: "#E2E6EC",
        risk: { high: "#C2362B", medium: "#C77700", low: "#1E8A5A" },
      },
      borderRadius: { "2xl": "12px", xl: "10px", lg: "8px", md: "6px", sm: "4px" },
      boxShadow: {
        xs: "0 1px 2px 0 rgba(16,24,40,0.05)",
        card: "0 1px 2px 0 rgba(16,24,40,0.04), 0 1px 3px 0 rgba(16,24,40,0.06)",
        lift: "0 12px 28px -8px rgba(16,24,40,0.14), 0 4px 8px -4px rgba(16,24,40,0.06)",
        btn: "0 1px 2px 0 rgba(16,24,40,0.10), inset 0 1px 0 0 rgba(255,255,255,0.12)",
      },
    },
  },
  plugins: [],
};
