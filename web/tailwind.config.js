/** @type {import('tailwindcss').Config} */
// Sprint 7 look ("Noor mobile app design" canvas): warm ink ground, one gold accent,
// Newsreader for answers and passages, Inter for the interface.
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        ink: { 950: "#0E0D0B", 925: "#0B0A08", 900: "#15130F", 850: "#1A1813", 800: "#221F19", 700: "#2A261F", 600: "#3A342A", 500: "#4A4337" },
        gold: { 200: "#F0E3C2", 300: "#E2C27E", 400: "#D4AF63", 500: "#C9A24C", bubble: "#2A2418" },
        parchment: { DEFAULT: "#EDE6D6", 200: "#DDD5C3", 300: "#B8AF9C", 400: "#9C9483", 500: "#8A8272" },
        sage: "#8FD0A8",
      },
      fontFamily: {
        serif: ['"Newsreader"', "Georgia", "serif"],
        body: ['"Newsreader"', "Georgia", "serif"],
        ui: ['"Inter"', "system-ui", "sans-serif"],
      },
    },
  },
  plugins: [],
};
