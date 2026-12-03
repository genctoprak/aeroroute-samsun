/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        obsidian: {
          950: '#050912',
          900: '#0a101f',
          800: '#11192e',
          700: '#1a2540',
        },
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'Segoe UI', 'Roboto', 'sans-serif'],
      },
      boxShadow: {
        glowEmerald: '0 0 24px -4px rgba(16, 185, 129, 0.45)',
        glowSky: '0 0 24px -4px rgba(56, 189, 248, 0.4)',
      },
    },
  },
  plugins: [],
};
