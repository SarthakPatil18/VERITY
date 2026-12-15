import React from 'react';
import type { InvestigationStatus, Severity } from '../types/verity';

export const StatusBadge: React.FC<{ status: InvestigationStatus | string }> = ({
  status,
}) => {
  const styles: Record<string, string> = {
    FINALIZE: 'border-[#55533B] bg-[#55533B]/25 text-[#E8E1DA]',
    NEEDS_REVIEW: 'border-[#A85D35] bg-[#A85D35]/25 text-[#E8E1DA]',
    'Re-querying': 'border-[#A85D35] bg-[#A85D35]/25 text-[#E8E1DA]',
    Investigating: 'border-[#896343] bg-[#896343]/25 text-[#E8E1DA]',
    Pending: 'border-[#383137] bg-[#201D21] text-[#A69B96]',
    MALICIOUS: 'border-[#772B35] bg-[#772B35]/35 text-[#E8E1DA]',
    BENIGN: 'border-[#55533B] bg-[#55533B]/25 text-[#E8E1DA]',
  };

  return (
    <span
      className={`inline-flex items-center rounded border px-2 py-0.5 font-mono text-[11px] font-medium ${
        styles[status] || 'border-[#383137] bg-[#201D21] text-[#A69B96]'
      }`}
    >
      {status}
    </span>
  );
};

export const SeverityBadge: React.FC<{ severity: Severity }> = ({ severity }) => {
  const styles: Record<Severity, string> = {
    Critical: 'border-[#772B35] bg-[#772B35]/40 text-[#E8E1DA]',
    High: 'border-[#A34A48]/70 bg-[#772B35]/25 text-[#E8E1DA]',
    Medium: 'border-[#A85D35]/60 bg-[#A85D35]/20 text-[#E8E1DA]',
    Low: 'border-[#55533B] bg-[#55533B]/20 text-[#A69B96]',
  };

  return (
    <span
      className={`inline-flex items-center rounded border px-2 py-0.5 font-mono text-[11px] ${styles[severity]}`}
    >
      {severity}
    </span>
  );
};
