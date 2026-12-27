; Tornello, l'installatore con Inno Setup 6.
; Autori: Gabriele Battaglia (IZ4APU) & ClaudIA (Claude Opus 5.6, UltraCode).
; Nasce il 27 dicembre 2026 con la 12.3.0, sul modello di Orologic.iss (issue 93).
;
; Si compila con python setup_maker.py, dopo PyInstaller e zip_maker.py: lo script passa la versione
; di src/version.py. L'installatore affianca lo zip, che resta e che l'aggiornamento automatico usa
; sempre. Si installa per utente, senza amministratore, perche' Tornello scrive i suoi dati accanto
; all'eseguibile e l'aggiornamento automatico sostituisce i file nella sua cartella.
; Chi ha gia' Tornello portatile sceglie la sua cartella: l'installatore lo riconosce, lo dice, e
; sostituisce il solo programma. I dati non si copiano, non si spostano e non si cancellano mai,
; nemmeno disinstallando: ci sono dentro anni di tornei (Gabriele, 27 dicembre 2026).
; Nel menu Start c'e' la sola finestra: la riga di comando se ne va con la issue 100.

#ifndef Versione
  #error Manca la versione: si compila con python setup_maker.py
#endif

[Setup]
; L'identita' dell'installazione: non cambia mai, e non e' quella di nessun altro programma del parco.
; La stessa e' in src/installazione.py.
AppId={{AA977202-43D2-4037-A582-8B7200E4FE9C}
AppName=Tornello
AppVersion={#Versione}
AppVerName=Tornello {#Versione}
AppPublisher=Gabriele Battaglia (IZ4APU)
AppPublisherURL=https://github.com/GabrieleBattaglia/Tornello
AppSupportURL=https://github.com/GabrieleBattaglia/Tornello/issues
AppUpdatesURL=https://github.com/GabrieleBattaglia/Tornello/releases
VersionInfoVersion={#Versione}
; La licenza AGPL 3, da accettare prima di installare.
LicenseFile=LICENSE
; Per utente: con PrivilegesRequired=lowest {autopf} e' la cartella Programs di AppData\Local.
PrivilegesRequired=lowest
DefaultDirName={autopf}\Tornello
; Con Sfoglia la cartella scelta resta quella: di serie Inno Setup le aggiunge \Tornello in coda, e
; chi indica il suo Tornello in una cartella di altro nome finirebbe in una nuova, senza i suoi dati.
AppendDefaultDirName=no
; La pagina della cartella c'e' sempre, anche aggiornando, con la cartella di prima gia' scritta: chi
; ha installato in quella proposta deve poter tornare alla sua.
DisableDirPage=no
; La domanda sulla cartella che c'e' gia' la fa NextButtonClick, che distingue quella di Tornello.
DirExistsWarning=no
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=.
; Il nome e' fisso, senza la versione, perche' il link releases/latest/download/Tornello-Setup.exe
; degli annunci valga per ogni release.
OutputBaseFilename=Tornello-Setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; Le lingue di Tornello, scelte all'avvio dell'installatore. Il portoghese e' quello del Brasile,
; come in locales/pt.
ShowLanguageDialog=yes
UninstallDisplayName=Tornello
UninstallDisplayIcon={app}\tornello.exe
; Tornello aperto tiene il primo con la finestra e il secondo con la riga di comando (tornello.py):
; installazione e disinstallazione chiedono di chiuderlo.
AppMutex=Tornello,TornelloConsole
CloseApplications=yes
RestartApplications=no
; [InstallDelete] viene prima della copia: annullando a meta' resterebbe un Tornello senza _internal.
; Annulla c'e' in tutte le pagine di prima.
AllowCancelDuringInstall=no

[Languages]
Name: "italiano"; MessagesFile: "compiler:Languages\Italian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "espanol"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "francais"; MessagesFile: "compiler:Languages\French.isl"
Name: "portugues"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Messages]
; La frase subito prima del campo della cartella, che lo screen reader legge con lui.
italiano.SelectDirBrowseLabel=Se hai già Tornello in una tua cartella, scegli quella: si sostituisce soltanto il programma, e i tuoi tornei e i tuoi dati restano dove sono.%nPer continuare premi Avanti. Per scegliere un'altra cartella premi Sfoglia.
english.SelectDirBrowseLabel=If you already have Tornello in a folder of your own, choose that one: only the program is replaced, and your tournaments and your data stay where they are.%nTo continue, press Next. To choose another folder, press Browse.
espanol.SelectDirBrowseLabel=Si ya tienes Tornello en una carpeta tuya, elige esa: solo se sustituye el programa, y tus torneos y tus datos se quedan donde están.%nPara continuar, pulsa Siguiente. Para elegir otra carpeta, pulsa Examinar.
francais.SelectDirBrowseLabel=Si vous avez déjà Tornello dans un dossier à vous, choisissez celui-là : seul le programme est remplacé, et vos tournois et vos données restent où ils sont.%nPour continuer, appuyez sur Suivant. Pour choisir un autre dossier, appuyez sur Parcourir.
portugues.SelectDirBrowseLabel=Se você já tem o Tornello em uma pasta sua, escolha essa: só o programa é substituído, e os seus torneios e os seus dados ficam onde estão.%nPara continuar, pressione Avançar. Para escolher outra pasta, pressione Procurar.
; La conferma della disinstallazione: quella di serie dice che si toglie tutto.
italiano.ConfirmUninstall=Vuoi togliere %1 da questo computer? Si toglie soltanto il programma: tornei, archivio, copie di sicurezza, database dei giocatori e impostazioni restano nella loro cartella.
english.ConfirmUninstall=Do you want to remove %1 from this computer? Only the program is removed: tournaments, archive, backups, player database and settings stay in their folder.
espanol.ConfirmUninstall=¿Quieres quitar %1 de este ordenador? Solo se quita el programa: torneos, archivo, copias de seguridad, base de datos de jugadores y configuración se quedan en su carpeta.
francais.ConfirmUninstall=Voulez-vous retirer %1 de cet ordinateur ? Seul le programme est retiré : tournois, archive, copies de sauvegarde, base de données des joueurs et paramètres restent dans leur dossier.
portugues.ConfirmUninstall=Quer remover o %1 deste computador? Só o programa é removido: torneios, arquivo de torneios, cópias de segurança, banco de dados de jogadores e configurações ficam na pasta onde estão.
; Con qualche file rimasto, quella di serie invita a toglierlo a mano: nella cartella ci sono i tornei.
italiano.UninstalledMost=Disinstallazione di %1 completata.%n%nQualche file del programma era in uso ed è rimasto. Non cancellare la cartella intera: dentro ci sono anche i tuoi tornei.
english.UninstalledMost=%1 uninstall complete.%n%nSome program files were in use and are still there. Do not delete the whole folder: your tournaments are in it too.
espanol.UninstalledMost=Desinstalación de %1 completada.%n%nAlgunos archivos del programa estaban en uso y siguen ahí. No borres la carpeta entera: dentro están también tus torneos.
francais.UninstalledMost=Désinstallation de %1 terminée.%n%nCertains fichiers du programme étaient utilisés et sont encore là. Ne supprimez pas le dossier entier : il contient aussi vos tournois.
portugues.UninstalledMost=Desinstalação do %1 concluída.%n%nAlguns arquivos do programa estavam em uso e ainda estão lá. Não apague a pasta inteira: nela também estão os seus torneios.

[CustomMessages]
italiano.TornelloCeGia=In questa cartella c'è già Tornello:%n%1%nSi sostituisce soltanto il programma. Tornei, archivio, copie di sicurezza, database dei giocatori e impostazioni restano come sono.%nInstallo qui?
english.TornelloCeGia=Tornello is already in this folder:%n%1%nOnly the program is replaced. Tournaments, archive, backups, player database and settings stay as they are.%nInstall here?
espanol.TornelloCeGia=Tornello ya está en esta carpeta:%n%1%nSolo se sustituye el programa. Torneos, archivo, copias de seguridad, base de datos de jugadores y configuración se quedan como están.%n¿Instalo aquí?
francais.TornelloCeGia=Tornello est déjà dans ce dossier :%n%1%nSeul le programme est remplacé. Tournois, archive, copies de sauvegarde, base de données des joueurs et paramètres restent tels quels.%nInstaller ici ?
portugues.TornelloCeGia=O Tornello já está nesta pasta:%n%1%nSó o programa é substituído. Torneios, arquivo de torneios, cópias de segurança, banco de dados de jogadores e configurações ficam como estão.%nInstalo aqui?
italiano.IDatiRestano=I tuoi dati restano in questa cartella:%n%1%nPer ritrovarli, reinstalla Tornello lì.
english.IDatiRestano=Your data stay in this folder:%n%1%nTo find them again, reinstall Tornello there.
espanol.IDatiRestano=Tus datos se quedan en esta carpeta:%n%1%nPara volver a encontrarlos, reinstala Tornello allí.
francais.IDatiRestano=Vos données restent dans ce dossier :%n%1%nPour les retrouver, réinstallez Tornello à cet endroit.
portugues.IDatiRestano=Os seus dados ficam nesta pasta:%n%1%nPara encontrá-los de novo, reinstale o Tornello lá.
italiano.AltroProgramma=In questa cartella c'è un altro programma, che non funzionerebbe più:%n%1%nScegli un'altra cartella.
english.AltroProgramma=There is another program in this folder, and it would stop working:%n%1%nChoose another folder.
espanol.AltroProgramma=En esta carpeta hay otro programa, que dejaría de funcionar:%n%1%nElige otra carpeta.
francais.AltroProgramma=Ce dossier contient un autre programme, qui ne fonctionnerait plus :%n%1%nChoisissez un autre dossier.
portugues.AltroProgramma=Nesta pasta há outro programa, que deixaria de funcionar:%n%1%nEscolha outra pasta.

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
; Prima di installare, via le cartelle del programma lasciate da una versione precedente. Un Tornello
; preso dallo zip ha in _internal il suo manifesto: se restasse, al primo avvio pulisci_residui
; cancellerebbe tutti i file nuovi che quel manifesto non elenca. I dati stanno fuori da _internal,
; accanto all'eseguibile, e restano dove sono.
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\_internal_vecchio"

[Files]
; Il pacchetto a cartella di PyInstaller, senza i dati che una prova avesse lasciato in dist, gli
; stessi che zip_maker.py lascia fuori dallo zip. Ogni motivo comincia con la barra rovesciata, che
; lo lega alla cartella dell'eseguibile, e ogni cartella e' scritta anche col suo contenuto, perche'
; createallsubdirs creerebbe quelle vuote.
Source: "dist\tornello\*"; DestDir: "{app}"; Excludes: "\Tornello - *,\*.pgn,\selected_language.json,\fide_ratings*,\Closed Tournaments,\Closed Tournaments\*,\backup,\backup\*,\scambio_orologic,\scambio_orologic\*,\*.log,\*.tmp,\*.bak,\*.zip,\_internal\bbppairings\input_bbp.trf,\_internal\bbppairings\output_*.txt"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Tornello"; Filename: "{app}\tornello.exe"
Name: "{autodesktop}\Tornello"; Filename: "{app}\tornello.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\tornello.exe"; Description: "{cm:LaunchProgram,Tornello}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; L'aggiornamento automatico puo' portare in _internal file che l'installatore non conosce: la
; cartella del programma si toglie intera. I dati stanno fuori da _internal, e non si toccano.
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\_internal_vecchio"

[Code]
// Vero se nella cartella c'e' qualcosa che risponde al motivo.
function Contiene(const Cartella, Motivo: String): Boolean;
var
  Trovato: TFindRec;
begin
  Result := False;
  if FindFirst(AddBackslash(Cartella) + Motivo, Trovato) then
  try
    repeat
      Result := (Trovato.Name <> '.') and (Trovato.Name <> '..');
    until Result or not FindNext(Trovato);
  finally
    FindClose(Trovato);
  end;
end;

// Vero se nella cartella c'e' un Tornello: il programma, anche rimasto senza eseguibile, o i soli
// dati lasciati da una disinstallazione, cioe' tornei, database dei giocatori e impostazioni.
function CeTornello(const Cartella: String): Boolean;
begin
  Result := Contiene(Cartella, 'tornello.exe') or Contiene(Cartella, 'Tornello - *.json') or
    DirExists(AddBackslash(Cartella) + '_internal\bbppairings');
end;

// Lasciando la pagina della cartella. La _internal di un altro programma non si tocca, nemmeno in
// un'installazione silenziosa, perche' [InstallDelete] la cancellerebbe. Un Tornello che c'e' gia' si
// riconosce e si dice, e per un'altra cartella non vuota si fa la domanda di serie di Inno Setup.
// Aggiornando Tornello dov'era gia' installato non c'e' niente da chiedere.
function NextButtonClick(CurPageID: Integer): Boolean;
var
  Cartella: String;
begin
  Result := True;
  if CurPageID <> wpSelectDir then
    Exit;
  Cartella := WizardDirValue;
  if not CeTornello(Cartella) and DirExists(AddBackslash(Cartella) + '_internal') then
  begin
    Result := False;
    if not WizardSilent then
      MsgBox(FmtMessage(CustomMessage('AltroProgramma'), [Cartella]), mbError, MB_OK);
    Exit;
  end;
  if WizardSilent or (CompareText(RemoveBackslash(Cartella), RemoveBackslash(WizardForm.PrevAppDir)) = 0) then
    Exit;
  if CeTornello(Cartella) then
    Result := MsgBox(FmtMessage(CustomMessage('TornelloCeGia'), [Cartella]), mbConfirmation, MB_YESNO) = IDYES
  else if Contiene(Cartella, '*') then
    Result := MsgBox(FmtMessage(SetupMessage(msgDirExists), [Cartella]), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES;
end;

// La cartella si toglie solo se e' rimasta vuota; se no dentro ci sono i dati, e si dice dove.
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Cartella: String;
begin
  if CurUninstallStep <> usPostUninstall then
    Exit;
  Cartella := ExpandConstant('{app}');
  RemoveDir(Cartella);
  if DirExists(Cartella) and not UninstallSilent then
    MsgBox(FmtMessage(CustomMessage('IDatiRestano'), [Cartella]), mbInformation, MB_OK);
end;
