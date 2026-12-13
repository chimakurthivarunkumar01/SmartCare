/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#17243b",
        muted: "#718096",
        brand: "#256c68",
        "brand-dark": "#1b5653",
        canvas: "#f6f8fc",
        line: "#e5eaf1",
      },
      boxShadow: {
        soft: "0 12px 40px rgba(29, 48, 77, 0.06)",
      },
    },
  },
  plugins: [],
};
