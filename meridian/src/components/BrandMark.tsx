export function BrandMark({ className = 'h-8 w-8' }: { className?: string }) {
  return (
    <div
      className={`flex shrink-0 items-center justify-center overflow-hidden rounded-lg border border-[#363741] bg-[#2C2D36] p-1 ${className}`}
    >
      <img
        src="/baddrop-logo.png"
        alt="BadDrop"
        className="h-full w-full object-contain"
      />
    </div>
  );
}
