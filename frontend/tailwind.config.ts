import type { Config } from 'tailwindcss';
const config: Config = { content: ['./app/**/*.{js,ts,jsx,tsx,mdx}','./components/**/*.{js,ts,jsx,tsx,mdx}'], theme: { extend: { colors: { ink:'#080D18', panel:'#101827', line:'#202D40', mint:'#5EEAD4', sky:'#60A5FA' }, boxShadow: { glow:'0 0 50px rgba(45,212,191,.12)' } } }, plugins: [] };
export default config;
