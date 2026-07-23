import { useRef, useEffect, useState } from "react";

export function useResizer(initialSize = 340, minSize = 250, maxSize = null) {
  const [size, setSize] = useState(initialSize);
  const [isDragging, setIsDragging] = useState(false);
  const elementRef = useRef(null);

  useEffect(() => {
    if (!isDragging) return;

    const handleMouseMove = (e) => {
      let newSize = e.clientX;

      // Constrain to min and max
      if (newSize < minSize) newSize = minSize;
      if (maxSize && newSize > maxSize) newSize = maxSize;

      setSize(newSize);
    };

    const handleMouseUp = () => {
      setIsDragging(false);
      document.body.style.cursor = "auto";
      document.body.style.userSelect = "auto";
    };

    document.addEventListener("mousemove", handleMouseMove);
    document.addEventListener("mouseup", handleMouseUp);

    return () => {
      document.removeEventListener("mousemove", handleMouseMove);
      document.removeEventListener("mouseup", handleMouseUp);
    };
  }, [isDragging, minSize, maxSize]);

  const onMouseDown = () => {
    setIsDragging(true);
    document.body.style.cursor = "col-resize";
    document.body.style.userSelect = "none";
  };

  return { size, isDragging, onMouseDown, elementRef };
}

export function useVerticalResizer(initialSize = "40%", minSize = 150) {
  const [size, setSize] = useState(initialSize);
  const [isDragging, setIsDragging] = useState(false);
  const elementRef = useRef(null);

  useEffect(() => {
    if (!isDragging) return;

    const parentRect = elementRef.current?.parentElement?.getBoundingClientRect();
    if (!parentRect) return;

    const handleMouseMove = (e) => {
      const newHeight = e.clientY - parentRect.top;

      if (newHeight >= minSize && newHeight <= parentRect.height - minSize) {
        setSize(`${newHeight}px`);
      }
    };

    const handleMouseUp = () => {
      setIsDragging(false);
      document.body.style.cursor = "auto";
      document.body.style.userSelect = "auto";
    };

    document.addEventListener("mousemove", handleMouseMove);
    document.addEventListener("mouseup", handleMouseUp);

    return () => {
      document.removeEventListener("mousemove", handleMouseMove);
      document.removeEventListener("mouseup", handleMouseUp);
    };
  }, [isDragging, minSize]);

  const onMouseDown = () => {
    setIsDragging(true);
    document.body.style.cursor = "row-resize";
    document.body.style.userSelect = "none";
  };

  return { size, isDragging, onMouseDown, elementRef };
}

