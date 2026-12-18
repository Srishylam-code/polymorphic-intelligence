import React, { useEffect, useRef, useState } from "react";

/**
 * Refined frosted-glass bento card with subtle micro-tilt on fine pointers.
 */
export default function BentoCard({
  children,
  className = "",
  spanClass = "bento-span-4",
  as: Component = "article",
  disableTilt = false,
  ...rest
}) {
  const cardRef = useRef(null);
  const [tiltStyle, setTiltStyle] = useState(undefined);
  const [canTilt, setCanTilt] = useState(false);

  useEffect(() => {
    if (disableTilt || typeof window === "undefined") {
      setCanTilt(false);
      return;
    }
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const finePointer = window.matchMedia("(pointer: fine)").matches;
    setCanTilt(!reducedMotion && finePointer);
  }, [disableTilt]);

  const handlePointerMove = (e) => {
    if (!canTilt || !cardRef.current) return;
    const rect = cardRef.current.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const x = (e.clientX - rect.left) / rect.width - 0.5;
    const y = (e.clientY - rect.top) / rect.height - 0.5;
    const rotateY = (x * 2.5).toFixed(2);
    const rotateX = (-y * 2.5).toFixed(2);
    setTiltStyle({
      transform: `perspective(1000px) rotateX(${rotateX}deg) rotateY(${rotateY}deg)`,
    });
  };

  const handlePointerLeave = () => {
    if (!canTilt) return;
    setTiltStyle({
      transform: "perspective(1000px) rotateX(0deg) rotateY(0deg)",
    });
  };

  return (
    <Component
      ref={cardRef}
      className={`bento-card ${spanClass} ${className}`.trim()}
      style={tiltStyle}
      onPointerMove={handlePointerMove}
      onPointerLeave={handlePointerLeave}
      {...rest}
    >
      {children}
    </Component>
  );
}
