import { useId } from "react";

interface MascotProps {
  className?: string;
  searching?: boolean;
  variant?: "red" | "mono";
  alt?: string;
}

/**
 * Static felt folder mascot with independently animated eyes.
 * Body stays completely still while pupils smoothly look around (or scan faster while searching).
 */
export function Mascot({
  className = "w-9 h-9",
  searching = false,
  variant = "red",
  alt = "MyContext Mascot",
}: MascotProps) {
  const uid = useId().replace(/:/g, "");
  const leftClipId = `mascot-eye-left-${uid}`;
  const rightClipId = `mascot-eye-right-${uid}`;
  const eyeAnimClass = searching
    ? "animate-mascot-eyes-search"
    : "animate-mascot-eyes";
  const bodySrc = variant === "mono" ? "/mascot-mono-body.png" : "/mascot-body.png";

  return (
    <div
      className={`relative inline-block shrink-0 select-none ${className}`}
      role="img"
      aria-label={alt}
    >
      <img
        src={bodySrc}
        alt={alt}
        draggable={false}
        className="w-full h-full object-contain block pointer-events-none"
      />
      <svg
        viewBox="0 0 895 895"
        className="absolute inset-0 w-full h-full pointer-events-none"
        aria-hidden="true"
      >
        <defs>
          <clipPath id={leftClipId}>
            <ellipse cx="417" cy="412" rx="102" ry="93" />
          </clipPath>
          <clipPath id={rightClipId}>
            <ellipse cx="649" cy="374" rx="92" ry="94" />
          </clipPath>
        </defs>

        {/* Left eye pupil + specular highlight */}
        <g clipPath={`url(#${leftClipId})`}>
          <g className={eyeAnimClass}>
            <ellipse cx="430" cy="408" rx="48" ry="66" fill="#0d0d0d" />
            <circle cx="443" cy="372" r="10.5" fill="#ffffff" />
          </g>
        </g>

        {/* Right eye pupil + specular highlight */}
        <g clipPath={`url(#${rightClipId})`}>
          <g className={eyeAnimClass}>
            <ellipse cx="659" cy="374" rx="46" ry="61" fill="#0d0d0d" />
            <circle cx="671" cy="340" r="10" fill="#ffffff" />
          </g>
        </g>
      </svg>
    </div>
  );
}
