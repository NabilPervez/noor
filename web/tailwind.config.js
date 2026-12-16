/** @type {import('tailwindcss').Config} */
// Dec 2026 look: Claude-style light theme. Warm ivory paper, near-black ink text, one clay accent,
// Newsreader for answers and passages, Inter for the interface.
// Token names are kept from the Sprint 7 dark theme so App.jsx did not need a rewrite:
//   ink-*       = surfaces and borders (950 is the page, 900 the cards, 600-700 the borders)
//   parchment-* = text (DEFAULT is body text, 300-500 get quieter)
//   gold-*      = the clay accent; gold-bubble/gold-200 = the user's message bubble
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        ink: { 950: "#FAF9F5", 925: "#F5F4EE", 900: "#FFFFFF", 850: "#FDFCF8", 800: "#F0EEE6", 700: "#E8E6DC", 600: "#DEDCD1", 500: "#C2C0B6" },
        gold: { 200: "#3D3D3A", 300: "#B5573A", 400: "#C96442", 500: "#A9512F", bubble: "#F0EEE6" },
        parchment: { DEFAULT: "#1F1E1D", 200: "#3D3D3A", 300: "#5E5D59", 400: "#73726C", 500: "#87867F" },
        sage: "#5B7B45",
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
