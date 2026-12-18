import React, { Component, useEffect, useRef, useState } from "react";
import { Canvas, useFrame } from "@react-three/fiber";

class WebGLErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false };
  }

  static getDerivedStateFromError() {
    return { hasError: true };
  }

  render() {
    if (this.state.hasError) {
      return this.props.fallback;
    }
    return this.props.children;
  }
}

function KernelCoreMesh({ pointerRef }) {
  const groupRef = useRef(null);
  const innerRef = useRef(null);
  const ringRef = useRef(null);

  useFrame((state, delta) => {
    const t = state.clock.getElapsedTime();
    if (groupRef.current) {
      const targetX = (pointerRef.current?.y || 0) * 0.25;
      const targetY = (pointerRef.current?.x || 0) * 0.35 + t * 0.12;
      groupRef.current.rotation.x += (targetX - groupRef.current.rotation.x) * Math.min(1, delta * 3);
      groupRef.current.rotation.y += (targetY - groupRef.current.rotation.y) * Math.min(1, delta * 3);
    }
    if (innerRef.current) {
      innerRef.current.rotation.y = -t * 0.16;
    }
    if (ringRef.current) {
      ringRef.current.rotation.z = t * 0.14;
    }
  });

  return (
    <group ref={groupRef}>
      <ambientLight intensity={0.45} />
      <directionalLight position={[5, 6, 5]} intensity={1.8} color="#E2E8F0" />
      <pointLight position={[3, 2, 4]} intensity={12} color="#6366F1" />
      <pointLight position={[-4, -2, 3]} intensity={9} color="#06B6D4" />

      {/* Outer precision lattice */}
      <mesh>
        <icosahedronGeometry args={[1.52, 1]} />
        <meshStandardMaterial
          color="#64748B"
          roughness={0.35}
          metalness={0.8}
          wireframe
          transparent
          opacity={0.28}
        />
      </mesh>

      {/* Sculptural satin-metallic core */}
      <mesh ref={innerRef}>
        <icosahedronGeometry args={[0.92, 0]} />
        <meshStandardMaterial
          color="#1E293B"
          emissive="#312E81"
          emissiveIntensity={0.32}
          roughness={0.22}
          metalness={0.88}
        />
      </mesh>

      {/* Hairline equatorial orbit */}
      <mesh ref={ringRef} rotation={[Math.PI / 2.6, 0.25, 0]}>
        <torusGeometry args={[1.95, 0.014, 16, 96]} />
        <meshStandardMaterial
          color="#06B6D4"
          emissive="#06B6D4"
          emissiveIntensity={0.35}
          roughness={0.2}
          transparent
          opacity={0.65}
        />
      </mesh>
    </group>
  );
}

function StaticKernelGlow() {
  return (
    <div className="hero-static-glow" aria-hidden="true">
      <div className="hero-glow-orb hero-glow-indigo" />
      <div className="hero-glow-orb hero-glow-cyan" />
      <div className="hero-glow-ring" />
    </div>
  );
}

/**
 * Interactive React Three Fiber centerpiece floating seamlessly in the hero.
 * Falls back cleanly to a subtle radial glow on low-spec hardware or reduced motion.
 */
export default function HeroKernel3D() {
  const [useWebGL, setUseWebGL] = useState(false);
  const pointerRef = useRef({ x: 0, y: 0 });

  useEffect(() => {
    if (typeof window === "undefined") return;
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const lowCpu =
      typeof navigator.hardwareConcurrency === "number" &&
      navigator.hardwareConcurrency <= 2;
    const lowRam =
      typeof navigator.deviceMemory === "number" && navigator.deviceMemory <= 2;

    if (reducedMotion || lowCpu || lowRam) {
      setUseWebGL(false);
      return;
    }

    try {
      const testCanvas = document.createElement("canvas");
      const gl =
        testCanvas.getContext("webgl2") ||
        testCanvas.getContext("webgl") ||
        testCanvas.getContext("experimental-webgl");
      setUseWebGL(Boolean(gl));
    } catch {
      setUseWebGL(false);
    }
  }, []);

  const handlePointerMove = (e) => {
    const rect = e.currentTarget.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    pointerRef.current = {
      x: ((e.clientX - rect.left) / rect.width) * 2 - 1,
      y: -(((e.clientY - rect.top) / rect.height) * 2 - 1),
    };
  };

  const handlePointerLeave = () => {
    pointerRef.current = { x: 0, y: 0 };
  };

  return (
    <div
      className="hero-3d-stage"
      onPointerMove={handlePointerMove}
      onPointerLeave={handlePointerLeave}
      aria-label="Interactive Polymorphic Intelligence 3D kernel geometry"
    >
      {useWebGL ? (
        <WebGLErrorBoundary fallback={<StaticKernelGlow />}>
          <Canvas
            dpr={[1, 1.75]}
            camera={{ position: [0, 0, 5.1], fov: 40 }}
            gl={{ antialias: true, alpha: true, powerPreference: "low-power" }}
          >
            <KernelCoreMesh pointerRef={pointerRef} />
          </Canvas>
        </WebGLErrorBoundary>
      ) : (
        <StaticKernelGlow />
      )}
    </div>
  );
}
