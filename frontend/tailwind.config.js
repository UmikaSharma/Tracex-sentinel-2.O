/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        institutional: {
          bg: '#F8FAFC',
          card: '#FFFFFF',
          'card-hover': '#F1F5F9',
          border: '#E2E8F0',
          'border-md': '#CBD5E1',
          'border-focus': '#94A3B8',
        },
        // Backwards compatibility alias for components
        sentinel: {
          bg: '#F8FAFC',
          surface: '#FFFFFF',
          card: '#FFFFFF',
          hover: '#F1F5F9',
          border: '#E2E8F0',
          'border-md': '#CBD5E1',
        },
        slate: {
          primary: '#0F172A',
          secondary: '#475569',
          muted: '#64748B',
          subtle: '#94A3B8',
        },
        accent: {
          teal: '#0F766E',
          'teal-hover': '#0D9488',
          'teal-subtle': '#F0FDFA',
          'teal-border': '#99F6E4',
          navy: '#1E3A5F',
          cyan: '#0D9488',
          blue: '#1E3A5F',
        },
        risk: {
          critical: '#DC2626',
          'critical-bg': '#FEF2F2',
          'critical-border': '#FECACA',
          high: '#EA580C',
          'high-bg': '#FFF7ED',
          'high-border': '#FED7AA',
          medium: '#D97706',
          'medium-bg': '#FFFBEB',
          'medium-border': '#FDE68A',
          low: '#059669',
          'low-bg': '#ECFDF5',
          'low-border': '#A7F3D0',
        },
        status: {
          pending: '#D97706',
          'pending-bg': '#FFFBEB',
          escalated: '#DC2626',
          'escalated-bg': '#FEF2F2',
          reviewed: '#0F766E',
          'reviewed-bg': '#F0FDFA',
          dismissed: '#64748B',
          'dismissed-bg': '#F8FAFC',
        },
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'BlinkMacSystemFont', 'Segoe UI', 'Roboto', 'sans-serif'],
        mono: ['JetBrains Mono', 'Cascadia Code', 'SFMono-Regular', 'Menlo', 'monospace'],
      },
      fontSize: {
        '2xs': ['0.6875rem', { lineHeight: '1rem' }],
      },
      boxShadow: {
        'card': '0 1px 3px 0 rgba(15, 23, 42, 0.05), 0 1px 2px -1px rgba(15, 23, 42, 0.05)',
        'card-hover': '0 4px 6px -1px rgba(15, 23, 42, 0.08), 0 2px 4px -2px rgba(15, 23, 42, 0.05)',
        'panel': '0 10px 15px -3px rgba(15, 23, 42, 0.08), 0 4px 6px -4px rgba(15, 23, 42, 0.04)',
      },
    },
  },
  plugins: [],
}
