import React from 'react';

interface BadgeProps {
  children: React.ReactNode;
  variant?: 'success' | 'warning' | 'danger' | 'info' | 'neutral' | 'paper';
  className?: string;
}

export const Badge: React.FC<BadgeProps> = ({ children, variant = 'neutral', className = '' }) => {
  const variantStyles = {
    success: 'bg-emerald-950/60 text-emerald-400 border-emerald-800/80',
    warning: 'bg-amber-950/60 text-amber-400 border-amber-800/80',
    danger: 'bg-rose-950/60 text-rose-400 border-rose-800/80',
    info: 'bg-sky-950/60 text-sky-400 border-sky-800/80',
    neutral: 'bg-gray-800/60 text-gray-300 border-gray-700',
    paper: 'bg-purple-950/60 text-purple-300 border-purple-800/80',
  };

  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-mono font-medium border ${variantStyles[variant]} ${className}`}
    >
      {children}
    </span>
  );
};
