import React from 'react';

interface TriakLogoProps {
  /** 'auto' switches TMBLACK (dark mode) / TMWHITE (light mode) automatically */
  variant?: 'auto' | 'dark' | 'light';
  className?: string;
  alt?: string;
}

/**
 * Logotipo oficial de TRIAK Manager.
 * Respeta proporción original del SVG (sin distorsión ni sombras difuminadas):
 * - TMBLACK.svg sobre fondos oscuros (#0D0D0D / #121212)
 * - TMWHITE.svg sobre fondos claros (#FFFFFF / #F8F9FA) e impresiones
 */
export const TriakLogo: React.FC<TriakLogoProps> = ({
  variant = 'auto',
  className = 'h-10 w-auto',
  alt = 'TRIAK Manager',
}) => {
  if (variant === 'dark') {
    return (
      <img
        src="/brand/TMBLACK.svg"
        alt={alt}
        className={`object-contain select-none ${className}`}
        draggable={false}
      />
    );
  }

  if (variant === 'light') {
    return (
      <img
        src="/brand/TMWHITE.svg"
        alt={alt}
        className={`object-contain select-none ${className}`}
        draggable={false}
      />
    );
  }

  return (
    <>
      <img
        src="/brand/TMBLACK.svg"
        alt={alt}
        className={`hidden dark:block object-contain select-none ${className}`}
        draggable={false}
      />
      <img
        src="/brand/TMWHITE.svg"
        alt={alt}
        className={`block dark:hidden object-contain select-none ${className}`}
        draggable={false}
      />
    </>
  );
};

export default TriakLogo;
