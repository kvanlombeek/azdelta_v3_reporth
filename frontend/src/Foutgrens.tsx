import { Component, type ReactNode } from "react";

// Vangt onverwachte renderfouten op, zodat de arts geen wit scherm krijgt maar een melding met de technische fout
// (enkel klasse en bericht van de fout; geen patiëntgegevens in de melding zelf, maar de foutmelding kan veldnamen bevatten).
export class Foutgrens extends Component<{ children: ReactNode }, { fout: Error | null }> {
  state = { fout: null as Error | null };

  static getDerivedStateFromError(fout: Error) {
    return { fout };
  }

  componentDidCatch(fout: Error, info: { componentStack?: string | null }) {
    console.error("Renderfout", fout, info.componentStack);
  }

  render() {
    const { fout } = this.state;
    if (!fout) return this.props.children;
    return (
      <div role="alert" className="mx-auto mt-16 max-w-xl rounded-xl bg-white p-6 shadow ring-1 ring-black/10">
        <h1 className="text-lg font-semibold text-primary">Er ging iets mis in het scherm</h1>
        <p className="mt-2 text-sm text-muted">
          Je ingevulde gegevens van dit scherm zijn mogelijk niet bewaard. Herlaad de pagina en probeer opnieuw. Blijft het gebeuren, geef dan onderstaande tekst door.
        </p>
        <pre className="mt-3 overflow-x-auto rounded-md bg-surface p-3 text-xs">{`${fout.name}: ${fout.message}\n${window.location.pathname}`}</pre>
        <button type="button" onClick={() => window.location.reload()} className="mt-4 rounded-lg bg-primary px-4 py-2 text-sm font-medium text-white">
          Pagina herladen
        </button>
      </div>
    );
  }
}
