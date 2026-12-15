import React from 'react';
import { Moon, Sun } from 'lucide-react';

interface ThemeToggleProps {
  theme: 'dark' | 'light';
  onToggle: () => void;
}

export const ThemeToggle: React.FC<ThemeToggleProps> = ({ theme, onToggle }) => {
  const isDark = theme === 'dark';
  return (
    <button
      onClick={onToggle}
      className="flex h-8 w-8 items-center justify-center rounded border border-[#383137] bg-[#171519] text-[#A69B96] transition-all hover:border-[#A85D35] hover:text-[#E8E1DA] cursor-pointer"
      title={isDark ? 'Switch to Light Mode' : 'Switch to Dark Mode'}
      aria-label={isDark ? 'Switch to Light Mode' : 'Switch to Dark Mode'}
    >
      {isDark ? <Sun className="h-4 w-4 text-[#A85D35]" /> : <Moon className="h-4 w-4 text-[#4B1825]" />}
    </button>
  );
};
