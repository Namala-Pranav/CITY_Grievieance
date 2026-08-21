/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        // Road-marking paint on asphalt: the palette of municipal works.
        asphalt: "#16181C",
        kerb: "#2A2E35",
        paint: "#F2F4F1",
        chalk: "#FFFFFF",
        slate: "#5A6068",
        chevron: "#E8B21C", // hazard yellow — primary accent
        signal: "#C6402C",  // vermilion — safety risk / overdue
        verdigris: "#2F6E5E", // oxidised brass — resolved / healthy
      },
      fontFamily: {
        display: ['Archivo', 'system-ui', 'sans-serif'],
        body: ['"Public Sans"', 'system-ui', 'sans-serif'],
        data: ['"JetBrains Mono"', 'ui-monospace', 'monospace'],
      },
      letterSpacing: { signage: "0.14em" },
      // Hairline rules at 12-15% read as drawn lines rather than borders.
      opacity: { 12: "0.12", 15: "0.15" },
    },
  },
  plugins: [],
};
