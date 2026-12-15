import React, { useEffect, useRef } from 'react';
import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { feature, mesh } from 'topojson-client';
import countriesAtlas from 'world-atlas/countries-110m.json';
import type { GlobeNode } from '../types/verity';

interface GlobeCanvasProps {
  nodes: GlobeNode[];
  selectedNodeId: string | null;
  theme: 'dark' | 'light';
  onSelectNode: (node: GlobeNode) => void;
  onHoverNode?: (node: GlobeNode | null, pos?: { x: number; y: number }) => void;
}

function latLonToVector3(lat: number, lon: number, radius: number): THREE.Vector3 {
  const phi = (90 - lat) * (Math.PI / 180);
  const theta = (lon + 180) * (Math.PI / 180);
  const x = -radius * Math.sin(phi) * Math.cos(theta);
  const z = radius * Math.sin(phi) * Math.sin(theta);
  const y = radius * Math.cos(phi);
  return new THREE.Vector3(x, y, z);
}

function buildEarthTexture(theme: 'dark' | 'light'): THREE.CanvasTexture {
  const width = 2048;
  const height = 1024;
  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext('2d');
  if (!ctx) return new THREE.CanvasTexture(canvas);

  const isDark = theme === 'dark';

  ctx.fillStyle = isDark ? '#110F14' : '#DDD6CC';
  ctx.fillRect(0, 0, width, height);

  ctx.strokeStyle = isDark
    ? 'rgba(56, 49, 55, 0.35)'
    : 'rgba(137, 99, 67, 0.16)';
  ctx.lineWidth = 1;
  for (let lon = -180; lon <= 180; lon += 15) {
    const x = ((lon + 180) / 360) * width;
    ctx.beginPath();
    ctx.moveTo(x, 0);
    ctx.lineTo(x, height);
    ctx.stroke();
  }
  for (let lat = -75; lat <= 75; lat += 15) {
    const y = ((90 - lat) / 180) * height;
    ctx.beginPath();
    ctx.moveTo(0, y);
    ctx.lineTo(width, y);
    ctx.stroke();
  }

  const atlas = countriesAtlas as any;
  const countriesGeo = feature(atlas, atlas.objects.countries) as any;
  const bordersGeo = mesh(atlas, atlas.objects.countries) as any;

  const projectRing = (ring: number[][]) => {
    ring.forEach(([lon, lat], idx) => {
      const x = ((lon + 180) / 360) * width;
      const y = ((90 - lat) / 180) * height;
      if (idx === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.closePath();
  };

  ctx.fillStyle = isDark ? '#272229' : '#C3B9AC';
  for (const feat of countriesGeo.features) {
    const geom = feat.geometry;
    if (!geom) continue;
    ctx.beginPath();
    if (geom.type === 'Polygon') {
      geom.coordinates.forEach(projectRing);
    } else if (geom.type === 'MultiPolygon') {
      geom.coordinates.forEach((poly: number[][][]) => poly.forEach(projectRing));
    }
    ctx.fill();
  }

  ctx.strokeStyle = isDark ? '#896343' : '#6E4C36';
  ctx.lineWidth = 1.2;
  if (bordersGeo && bordersGeo.coordinates) {
    ctx.beginPath();
    bordersGeo.coordinates.forEach((line: number[][]) => {
      line.forEach(([lon, lat], idx) => {
        const x = ((lon + 180) / 360) * width;
        const y = ((90 - lat) / 180) * height;
        if (idx === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
    });
    ctx.stroke();
  }

  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 8;
  return texture;
}

function buildCoastlineSegments(theme: 'dark' | 'light'): THREE.LineSegments {
  const atlas = countriesAtlas as any;
  const bordersGeo = mesh(atlas, atlas.objects.countries) as any;
  const positions: number[] = [];
  const radius = 1.004;

  if (bordersGeo && bordersGeo.coordinates) {
    for (const line of bordersGeo.coordinates as number[][][]) {
      for (let i = 0; i < line.length - 1; i++) {
        const [lon1, lat1] = line[i];
        const [lon2, lat2] = line[i + 1];
        if (Math.abs(lon2 - lon1) > 90) continue;
        const v1 = latLonToVector3(lat1, lon1, radius);
        const v2 = latLonToVector3(lat2, lon2, radius);
        positions.push(v1.x, v1.y, v1.z, v2.x, v2.y, v2.z);
      }
    }
  }

  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  const mat = new THREE.LineBasicMaterial({
    color: theme === 'dark' ? '#777451' : '#6B2233',
    transparent: true,
    opacity: theme === 'dark' ? 0.52 : 0.35,
  });
  return new THREE.LineSegments(geo, mat);
}

export const GlobeCanvas: React.FC<GlobeCanvasProps> = ({
  nodes,
  selectedNodeId,
  theme,
  onSelectNode,
  onHoverNode,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const selectedIdRef = useRef<string | null>(selectedNodeId);
  const onSelectRef = useRef(onSelectNode);
  const onHoverRef = useRef(onHoverNode);

  selectedIdRef.current = selectedNodeId;
  onSelectRef.current = onSelectNode;
  onHoverRef.current = onHoverNode;

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    const width = container.clientWidth || 720;
    const height = container.clientHeight || 720;

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(40, width / height, 0.1, 100);
    camera.position.set(0, 0.38, 2.75);

    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    container.innerHTML = '';
    container.appendChild(renderer.domElement);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.06;
    controls.enablePan = false;
    controls.minDistance = 1.75;
    controls.maxDistance = 4.4;
    controls.rotateSpeed = 0.65;
    controls.autoRotate = true;
    controls.autoRotateSpeed = 0.4;

    const earthGroup = new THREE.Group();
    scene.add(earthGroup);

    const earthTexture = buildEarthTexture(theme);
    const sphereGeo = new THREE.SphereGeometry(1, 64, 64);
    const sphereMat = new THREE.MeshPhongMaterial({
      map: earthTexture,
      specular: new THREE.Color(theme === 'dark' ? '#4B1825' : '#896343'),
      shininess: theme === 'dark' ? 18 : 10,
    });
    earthGroup.add(new THREE.Mesh(sphereGeo, sphereMat));

    const coastlines = buildCoastlineSegments(theme);
    earthGroup.add(coastlines);

    const atmosGeo = new THREE.SphereGeometry(1.045, 48, 48);
    const atmosMat = new THREE.MeshBasicMaterial({
      color: theme === 'dark' ? '#4B1825' : '#A85D35',
      transparent: true,
      opacity: theme === 'dark' ? 0.16 : 0.08,
      side: THREE.BackSide,
    });
    earthGroup.add(new THREE.Mesh(atmosGeo, atmosMat));

    const markerMeshes: THREE.Mesh[] = [];
    const ringMeshes: THREE.Mesh[] = [];
    const nodeVectors: THREE.Vector3[] = [];

    nodes.forEach((node) => {
      const pos = latLonToVector3(node.lat, node.lon, 1.015);
      nodeVectors.push(pos);

      const markerGeo = new THREE.SphereGeometry(0.026, 16, 16);
      const markerMat = new THREE.MeshBasicMaterial({
        color: node.id === selectedIdRef.current ? '#E8E1DA' : '#A85D35',
      });
      const marker = new THREE.Mesh(markerGeo, markerMat);
      marker.position.copy(pos);
      marker.userData = { node };
      earthGroup.add(marker);
      markerMeshes.push(marker);

      const ringGeo = new THREE.RingGeometry(0.036, 0.048, 24);
      const ringMat = new THREE.MeshBasicMaterial({
        color: '#A34A48',
        transparent: true,
        opacity: 0.72,
        side: THREE.DoubleSide,
      });
      const ring = new THREE.Mesh(ringGeo, ringMat);
      ring.position.copy(pos);
      ring.lookAt(pos.clone().multiplyScalar(2));
      earthGroup.add(ring);
      ringMeshes.push(ring);
    });

    for (let i = 0; i < nodeVectors.length; i++) {
      const a = nodeVectors[i];
      const b = nodeVectors[(i + 1) % nodeVectors.length];
      const mid = a
        .clone()
        .add(b)
        .multiplyScalar(0.5)
        .normalize()
        .multiplyScalar(1.22);
      const curve = new THREE.QuadraticBezierCurve3(a, mid, b);
      const arcGeo = new THREE.BufferGeometry().setFromPoints(curve.getPoints(44));
      const arcMat = new THREE.LineBasicMaterial({
        color: i % 2 === 0 ? '#A34A48' : '#896343',
        transparent: true,
        opacity: 0.64,
      });
      earthGroup.add(new THREE.Line(arcGeo, arcMat));
    }

    scene.add(new THREE.AmbientLight('#E8E1DA', theme === 'dark' ? 0.9 : 1.05));
    const keyLight = new THREE.DirectionalLight('#E8E1DA', theme === 'dark' ? 1.2 : 0.95);
    keyLight.position.set(4, 2.5, 4);
    scene.add(keyLight);
    const rimLight = new THREE.DirectionalLight('#A85D35', 0.65);
    rimLight.position.set(-4, -2, -3);
    scene.add(rimLight);

    const raycaster = new THREE.Raycaster();
    const pointer = new THREE.Vector2();
    let hoveredId: string | null = null;
    let pointerDownPos = { x: 0, y: 0 };

    const getHitNode = (clientX: number, clientY: number): GlobeNode | null => {
      const rect = renderer.domElement.getBoundingClientRect();
      pointer.x = ((clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -((clientY - rect.top) / rect.height) * 2 + 1;
      raycaster.setFromCamera(pointer, camera);
      const hits = raycaster.intersectObjects(markerMeshes, false);
      if (hits.length > 0) {
        return hits[0].object.userData.node as GlobeNode;
      }
      return null;
    };

    const handlePointerMove = (e: PointerEvent) => {
      const hit = getHitNode(e.clientX, e.clientY);
      hoveredId = hit ? hit.id : null;
      renderer.domElement.style.cursor = hit ? 'pointer' : 'grab';
      controls.autoRotate = !hit;
      if (onHoverRef.current) {
        const rect = renderer.domElement.getBoundingClientRect();
        onHoverRef.current(
          hit,
          hit ? { x: e.clientX - rect.left, y: e.clientY - rect.top } : undefined
        );
      }
    };

    const handlePointerDown = (e: PointerEvent) => {
      pointerDownPos = { x: e.clientX, y: e.clientY };
      renderer.domElement.style.cursor = 'grabbing';
    };

    const handlePointerUp = (e: PointerEvent) => {
      const dist = Math.hypot(e.clientX - pointerDownPos.x, e.clientY - pointerDownPos.y);
      renderer.domElement.style.cursor = hoveredId ? 'pointer' : 'grab';
      if (dist < 6) {
        const hit = getHitNode(e.clientX, e.clientY);
        if (hit) {
          onSelectRef.current(hit);
        }
      }
    };

    renderer.domElement.addEventListener('pointermove', handlePointerMove);
    renderer.domElement.addEventListener('pointerdown', handlePointerDown);
    renderer.domElement.addEventListener('pointerup', handlePointerUp);

    let animId = 0;
    let tick = 0;
    const animate = () => {
      animId = requestAnimationFrame(animate);
      tick += 0.04;
      markerMeshes.forEach((m, idx) => {
        const node = m.userData.node as GlobeNode;
        const active = node.id === selectedIdRef.current || node.id === hoveredId;
        const scale = active ? 1.45 : 1.0;
        m.scale.setScalar(scale);
        (m.material as THREE.MeshBasicMaterial).color.set(
          node.id === selectedIdRef.current
            ? theme === 'dark'
              ? '#E8E1DA'
              : '#6B2233'
            : active
            ? '#A34A48'
            : '#A85D35'
        );
        const pulse = 1 + Math.sin(tick + idx) * 0.22;
        ringMeshes[idx].scale.setScalar(active ? 1.55 : pulse);
      });
      controls.update();
      renderer.render(scene, camera);
    };
    animate();

    const handleResize = () => {
      if (!container) return;
      const w = container.clientWidth || 720;
      const h = container.clientHeight || 720;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    };
    window.addEventListener('resize', handleResize);

    return () => {
      cancelAnimationFrame(animId);
      window.removeEventListener('resize', handleResize);
      renderer.domElement.removeEventListener('pointermove', handlePointerMove);
      renderer.domElement.removeEventListener('pointerdown', handlePointerDown);
      renderer.domElement.removeEventListener('pointerup', handlePointerUp);
      controls.dispose();
      earthTexture.dispose();
      renderer.dispose();
    };
  }, [nodes, theme]);

  return (
    <div
      ref={containerRef}
      className="h-full w-full select-none"
      title="Drag to rotate Earth, scroll to zoom, click any marker to inspect"
    />
  );
};
