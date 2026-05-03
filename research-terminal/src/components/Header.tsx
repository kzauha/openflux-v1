import { Settings, BookOpen } from "lucide-react";

interface HeaderProps {
  onSettingsClick: () => void;
}

export function Header({ onSettingsClick }: HeaderProps) {
  return (
    <header className="h-10 flex items-center justify-between border-b border-border px-3 bg-background">
      <div className="flex items-center gap-2">
        <img
          src="/openflux-logo-transparent.png"
          alt="OpenFlux"
          className="w-6 h-6 object-contain invert brightness-0 contrast-200"
        />
        <span className="font-semibold text-sm tracking-tight text-foreground">OPENFLUX</span>
        <span className="section-label text-muted-foreground ml-1 hidden sm:inline">Quantitative Research Engine</span>
      </div>
      <div className="flex items-center gap-0.5">
        <button onClick={onSettingsClick} className="p-1.5 text-muted-foreground hover:text-foreground transition-colors">
          <Settings className="w-4 h-4" />
        </button>
        <button className="p-1.5 text-muted-foreground hover:text-foreground transition-colors">
          <BookOpen className="w-4 h-4" />
        </button>
      </div>
    </header>
  );
}
