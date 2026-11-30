/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        forest: { 50: "#eef5ef", 100: "#d5e8d8", 200: "#a9cfb0", 400: "#4f8f5c", 600: "#2c6b3a", 700: "#215530", 800: "#1a4326", 900: "#12301b" },
        leaf: { 400: "#7cbf4a", 500: "#5fa832", 600: "#4a8a26" },
        cream: { 50: "#fdfbf6", 100: "#f8f3e7", 200: "#efe5cc" },
        earth: { 400: "#a9825a", 500: "#8b6844", 600: "#6f5236", 700: "#553e28" },
      },
      fontFamily: { sans: ["Inter", "Noto Sans Devanagari", "system-ui", "sans-serif"] },
    },
  },
  plugins: [],
};
