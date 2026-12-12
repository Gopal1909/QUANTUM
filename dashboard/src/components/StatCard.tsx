import React from 'react';

interface StatCardProps {
  label: string;
  value: string | number;
  subValue?: string;
  trend?: 'up' | 'down' | 'neutral';
  prefix?: string;
  suffix?: string;
  isMono?: boolean;
}

export const StatCard: React.FC<StatCardProps> = ({
  label,
  value,
  subValue,
  trend = 'neutral',
  prefix,
  suffix,
  isMono = true,
}) => {
  const trendColor = {
    up: 'text-emerald-400',
    down: 'text-rose-400',
    neutral: 'text-gray-400',
  }[trend];

  return (
    <div className="bg-[#111827] border border-[#1F2937] hover:border-[#374151] rounded-lg p-4 transition-colors">
      <div className="text-xs uppercase tracking-wider text-gray-400 font-medium mb-1">
        {label}
      </div>
      <div className={`text-2xl font-semibold tracking-tight text-white ${isMono ? 'font-mono' : ''}`}>
        {prefix && <span className="text-gray-400 text-lg mr-1">{prefix}</span>}
        {value}
        {suffix && <span className="text-gray-400 text-sm ml-1">{suffix}</span>}
      </div>
      {subValue && (
        <div className={`text-xs mt-1 font-mono ${trendColor}`}>
          {subValue}
        </div>
      )}
    </div>
  );
};
