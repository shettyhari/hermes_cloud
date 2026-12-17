"use client";

import React from "react";

/**
 * The Lumen wordmark: "Lumen™" over an "AI AGENT PLATFORM" tagline framed by two
 * blue rules. Drawn with text rather than an image so it follows the theme: navy
 * on light backgrounds, near-white on dark ones.
 */
const SIZES = {
  sm: { word: "text-[28px]", tm: "text-[7px]", tag: "text-[6.5px] tracking-[0.2em]", gap: "gap-1", stack: "gap-1" },
  md: { word: "text-[36px]", tm: "text-[9px]", tag: "text-[8.5px] tracking-[0.2em]", gap: "gap-1.5", stack: "gap-1" },
  lg: { word: "text-[60px]", tm: "text-[13px]", tag: "text-[12.5px] tracking-[0.22em]", gap: "gap-2.5", stack: "gap-2" },
} as const;

export function LumenLogo({
  size = "md",
  tagline = true,
  className = "",
}: {
  size?: keyof typeof SIZES;
  tagline?: boolean;
  className?: string;
}) {
  const s = SIZES[size];
  return (
    <div className={`inline-grid ${s.stack} ${className}`} aria-label="Lumen, AI agent platform" role="img">
      <div className={`flex items-start font-brand font-bold leading-[0.95] tracking-[-0.02em] text-[rgb(var(--brand-ink))] ${s.word}`}>
        Lumen
        <span className={`ml-[0.08em] mt-[0.1em] font-semibold tracking-normal ${s.tm}`}>™</span>
      </div>
      {tagline && (
        <div className={`flex w-0 min-w-full items-center ${s.gap}`}>
          <span className="h-[1.5px] min-w-[6px] flex-1 rounded-full bg-[rgb(var(--brand-blue))]" />
          <span className={`whitespace-nowrap text-center font-brand font-medium uppercase text-[rgb(var(--brand-sub))] ${s.tag}`}>
            AI Agent Platform
          </span>
          <span className="h-[1.5px] min-w-[6px] flex-1 rounded-full bg-[rgb(var(--brand-blue))]" />
        </div>
      )}
    </div>
  );
}
