import type { Metadata } from "next";
import { Geist, JetBrains_Mono } from "next/font/google";

import { Shell } from "@/components/shell";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

// JetBrains Mono tient le rôle de Cascadia Code sur les machines qui ne
// l'ont pas installé : même dessin technique, chiffres tabulaires.
const jetbrainsMono = JetBrains_Mono({
  variable: "--font-jetbrains-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "Onda — analyse de données",
  description:
    "Onda : un agent d'analyse qui décrit les données, propose des angles et répond avec ses preuves et ses limites. Assistant : Sabi.",
};

const THEME_SCRIPT = `(function(){try{var t=localStorage.getItem("onda-theme")||"system";var d=t==="dark"||(t==="system"&&window.matchMedia("(prefers-color-scheme: dark)").matches);document.documentElement.dataset.theme=d?"dark":"light";}catch(e){}})();`;

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html
      lang="fr"
      suppressHydrationWarning
      className={`${geistSans.variable} ${jetbrainsMono.variable} h-full antialiased`}
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body className="min-h-full bg-canvas text-ink">
        <Shell>{children}</Shell>
      </body>
    </html>
  );
}
