import React, { useState, useCallback, useRef, useEffect } from 'react';
import {
  Box,
  Typography,
  IconButton,
  Chip,
  Button,
  Tooltip,
  Divider,
  TextField,
  InputAdornment,
  Tabs,
  Tab,
  CircularProgress,
  Collapse,
  List,
  ListItemButton,
  ListItemIcon,
  ListItemText,
  Badge,
} from '@mui/material';
import {
  PlayArrow as PlayIcon,
  ContentCopy as CopyIcon,
  Code as CodeIcon,
  Search as SearchIcon,
  SettingsOutlined as SettingsIcon,
  AccountTree as AccountTreeIcon,
  BugReport as BugReportIcon,
  Extension as ExtensionIcon,
  FolderOpen as FolderOpenIcon,
  InsertDriveFile as FileIcon,
  Close as CloseIcon,
  ChevronRight as ChevronRightIcon,
  ExpandMore as ExpandMoreIcon,
  MoreVert as MoreVertIcon,
  Undo as UndoIcon,
  Redo as RedoIcon,
  FormatAlignLeft as FormatIcon,
  SaveAlt as SaveIcon,
  KeyboardCommandKey as CommandIcon,
  Terminal as TerminalIcon,
  Description as DescriptionIcon,
  DataObject as DataObjectIcon,
  ErrorOutline as ErrorIcon,
  WarningAmber as WarningIcon,
  Info as InfoIcon,
  CheckCircle as CheckCircleIcon,
  Splitscreen as SplitIcon,
  DarkMode as DarkModeIcon,
  Notifications as NotificationsIcon,
  Sync as SyncIcon,
} from '@mui/icons-material';
import { CodeiumEditor, Document, Language } from '@codeium/react-code-editor';

// ─── Types ─────────────────────────────────────────────────────────
interface KRElixirEditorProps {
  code: string | null;
  codeDraft: string;
  codeDirty: boolean;
  codeSaving: boolean;
  codeTestRunning: boolean;
  codeTestTab: 'editor' | 'output' | 'terminal';
  codeTestOutput: string;
  codeTestError: string;
  testInputJson: string;
  terminalHistory: Array<{ type: 'input' | 'output' | 'error'; content: string; timestamp: Date }>;
  projectFiles: Record<string, string>;
  onCodeChange: (value: string) => void;
  onProjectFileChange: (filename: string, content: string) => void;
  onSave: () => void;
  onReset: () => void;
  onRunTest: () => void;
  onCheckSyntax: () => void;
  onCopy: () => void;
  onTestInputChange: (value: string) => void;
  onTestTabChange: (tab: 'editor' | 'output' | 'terminal') => void;
  onBack: () => void;
  onContinue: () => void;
}

// ─── KR Elixir Editor Logo (inline SVG) ────────────────────────────
const KRElixirLogo = ({ size = 24 }: { size?: number }) => (
  <Box
    component="img"
    src="/kr-elixir-editor-icon.svg"
    alt="KR Elixir"
    sx={{
      width: size,
      height: size,
      filter: 'drop-shadow(0 0 4px rgba(139, 92, 246, 0.5))',
    }}
  />
);

// ─── Activity Bar Icon ─────────────────────────────────────────────
const ActivityBarIcon = ({
  icon,
  label,
  active,
  onClick,
  badge,
}: {
  icon: React.ReactNode;
  label: string;
  active?: boolean;
  onClick?: () => void;
  badge?: number;
}) => (
  <Tooltip title={label} placement="right">
    <IconButton
      onClick={onClick}
      sx={{
        width: 48,
        height: 48,
        borderRadius: 0,
        color: active ? '#fff' : '#858585',
        borderLeft: active ? '2px solid #6366f1' : '2px solid transparent',
        background: active ? 'rgba(99, 102, 241, 0.08)' : 'transparent',
        transition: 'all 0.15s ease',
        '&:hover': {
          color: '#fff',
          background: 'rgba(255,255,255,0.05)',
        },
      }}
    >
      {badge ? (
        <Badge badgeContent={badge} color="primary" sx={{ '& .MuiBadge-badge': { fontSize: 10, height: 16, minWidth: 16 } }}>
          {icon}
        </Badge>
      ) : (
        icon
      )}
    </IconButton>
  </Tooltip>
);

// ─── File icon helper ──────────────────────────────────────────────
const getFileIcon = (filename: string) => {
  const ext = filename.split('.').pop()?.toLowerCase() || '';
  const name = filename.toLowerCase();
  if (name === 'dockerfile') return <DescriptionIcon sx={{ fontSize: 14, color: '#2496ed', mr: 1 }} />;
  if (name === '.gitignore') return <DescriptionIcon sx={{ fontSize: 14, color: '#f54d27', mr: 1 }} />;
  if (ext === 'py') return <DataObjectIcon sx={{ fontSize: 14, color: '#519aba', mr: 1 }} />;
  if (ext === 'md') return <DescriptionIcon sx={{ fontSize: 14, color: '#42a5f5', mr: 1 }} />;
  if (ext === 'txt') return <DescriptionIcon sx={{ fontSize: 14, color: '#a9b7c6', mr: 1 }} />;
  if (ext === 'yml' || ext === 'yaml') return <DescriptionIcon sx={{ fontSize: 14, color: '#cb171e', mr: 1 }} />;
  if (ext === 'json') return <DataObjectIcon sx={{ fontSize: 14, color: '#f5c842', mr: 1 }} />;
  return <DescriptionIcon sx={{ fontSize: 14, color: '#a9b7c6', mr: 1 }} />;
};

const getEditorLanguage = (filename: string): string => {
  const ext = filename.split('.').pop()?.toLowerCase() || '';
  const name = filename.toLowerCase();
  if (ext === 'py') return 'python';
  if (ext === 'md') return 'markdown';
  if (ext === 'json') return 'json';
  if (ext === 'yml' || ext === 'yaml') return 'yaml';
  if (name === 'dockerfile') return 'dockerfile';
  if (ext === 'txt' || ext === 'example') return 'plaintext';
  if (ext === 'sh') return 'shell';
  if (name === '.gitignore' || name === '.env.example') return 'plaintext';
  return 'plaintext';
};

const getCodeiumLanguage = (filename: string): Language => {
  const ext = filename.split('.').pop()?.toLowerCase() || '';
  const name = filename.toLowerCase();
  if (ext === 'py') return Language.PYTHON;
  if (ext === 'md') return Language.MARKDOWN;
  if (ext === 'json') return Language.JSON;
  if (ext === 'yml' || ext === 'yaml') return Language.YAML;
  if (name === 'dockerfile') return Language.DOCKERFILE;
  if (ext === 'sh') return Language.SHELL;
  return Language.PLAINTEXT;
};

// ─── Explorer Sidebar ──────────────────────────────────────────────
const ExplorerSidebar = ({ codeDraft, projectFiles, activeFile, openFiles, onFileSelect }: {
  codeDraft: string;
  projectFiles: Record<string, string>;
  activeFile: string;
  openFiles: string[];
  onFileSelect: (filename: string) => void;
}) => {
  const [expanded, setExpanded] = useState(true);
  const [outlineExpanded, setOutlineExpanded] = useState(true);
  const currentContent = activeFile === 'agent.py' ? codeDraft : (projectFiles[activeFile] || '');
  const functionMatches = currentContent.match(/def\s+\w+/g) || [];
  const classMatches = currentContent.match(/class\s+\w+/g) || [];

  const allFiles = ['agent.py', ...Object.keys(projectFiles).sort()];

  return (
    <Box sx={{ width: '100%', overflow: 'auto', height: '100%' }}>
      {/* Explorer Header */}
      <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', px: 2, py: 1 }}>
        <Typography variant="caption" sx={{ color: '#bbbbbb', fontWeight: 600, textTransform: 'uppercase', letterSpacing: 1, fontSize: '0.65rem' }}>
          Explorer
        </Typography>
        <IconButton size="small" sx={{ color: '#858585', '&:hover': { color: '#cccccc' } }}>
          <MoreVertIcon sx={{ fontSize: 16 }} />
        </IconButton>
      </Box>

      {/* Open Editors Section */}
      <Box>
        <ListItemButton sx={{ py: 0.3, px: 1, minHeight: 22, '&:hover': { bgcolor: 'rgba(255,255,255,0.05)' } }}>
          <ChevronRightIcon sx={{ fontSize: 14, color: '#cccccc', mr: 0.5, transform: 'rotate(90deg)' }} />
          <Typography variant="caption" sx={{ color: '#bbbbbb', fontWeight: 600, textTransform: 'uppercase', fontSize: '0.65rem' }}>
            Open Editors ({openFiles.length})
          </Typography>
        </ListItemButton>
        {openFiles.map((f) => (
          <ListItemButton
            key={f}
            onClick={() => onFileSelect(f)}
            sx={{
              py: 0.2, pl: 3, minHeight: 22,
              bgcolor: f === activeFile ? 'rgba(99, 102, 241, 0.12)' : 'transparent',
              '&:hover': { bgcolor: f === activeFile ? 'rgba(99, 102, 241, 0.18)' : 'rgba(255,255,255,0.05)' },
            }}
          >
            {getFileIcon(f)}
            <Typography variant="caption" sx={{ color: f === activeFile ? '#e8e8e8' : '#cccccc', fontSize: '0.75rem', fontWeight: f === activeFile ? 500 : 400 }}>{f}</Typography>
          </ListItemButton>
        ))}
      </Box>

      {/* Project Files Section */}
      <Box sx={{ mt: 0.5 }}>
        <ListItemButton onClick={() => setExpanded(!expanded)} sx={{ py: 0.3, px: 1, minHeight: 22, '&:hover': { bgcolor: 'rgba(255,255,255,0.05)' } }}>
          {expanded ? <ExpandMoreIcon sx={{ fontSize: 14, color: '#cccccc', mr: 0.5 }} /> : <ChevronRightIcon sx={{ fontSize: 14, color: '#cccccc', mr: 0.5 }} />}
          <Typography variant="caption" sx={{ color: '#bbbbbb', fontWeight: 600, textTransform: 'uppercase', fontSize: '0.65rem' }}>
            Agent Project ({allFiles.length} files)
          </Typography>
        </ListItemButton>
        <Collapse in={expanded}>
          {allFiles.map((f) => (
            <ListItemButton
              key={f}
              onClick={() => onFileSelect(f)}
              sx={{
                py: 0.2, pl: 3, minHeight: 22,
                bgcolor: f === activeFile ? 'rgba(99, 102, 241, 0.12)' : 'transparent',
                '&:hover': { bgcolor: f === activeFile ? 'rgba(99, 102, 241, 0.18)' : 'rgba(255,255,255,0.05)' },
              }}
            >
              {getFileIcon(f)}
              <Typography variant="caption" sx={{ color: f === activeFile ? '#e8e8e8' : '#cccccc', fontSize: '0.75rem', fontWeight: f === activeFile ? 500 : 400 }}>{f}</Typography>
            </ListItemButton>
          ))}
        </Collapse>
      </Box>

      {/* Outline Section */}
      <Box sx={{ mt: 1 }}>
        <ListItemButton onClick={() => setOutlineExpanded(!outlineExpanded)} sx={{ py: 0.3, px: 1, minHeight: 22, '&:hover': { bgcolor: 'rgba(255,255,255,0.05)' } }}>
          {outlineExpanded ? <ExpandMoreIcon sx={{ fontSize: 14, color: '#cccccc', mr: 0.5 }} /> : <ChevronRightIcon sx={{ fontSize: 14, color: '#cccccc', mr: 0.5 }} />}
          <Typography variant="caption" sx={{ color: '#bbbbbb', fontWeight: 600, textTransform: 'uppercase', fontSize: '0.65rem' }}>
            Outline
          </Typography>
        </ListItemButton>
        <Collapse in={outlineExpanded}>
          {classMatches.map((cls, i) => (
            <ListItemButton key={`cls-${i}`} sx={{ py: 0.2, pl: 3, minHeight: 22, '&:hover': { bgcolor: 'rgba(255,255,255,0.05)' } }}>
              <Box sx={{ width: 14, height: 14, borderRadius: '2px', bgcolor: '#e5a50a', display: 'flex', alignItems: 'center', justifyContent: 'center', mr: 1 }}>
                <Typography sx={{ fontSize: 9, fontWeight: 700, color: '#1e1e1e' }}>C</Typography>
              </Box>
              <Typography variant="caption" sx={{ color: '#cccccc', fontSize: '0.75rem' }}>{cls.replace('class ', '')}</Typography>
            </ListItemButton>
          ))}
          {functionMatches.map((fn, i) => (
            <ListItemButton key={`fn-${i}`} sx={{ py: 0.2, pl: 3, minHeight: 22, '&:hover': { bgcolor: 'rgba(255,255,255,0.05)' } }}>
              <Box sx={{ width: 14, height: 14, borderRadius: '2px', bgcolor: '#b180d7', display: 'flex', alignItems: 'center', justifyContent: 'center', mr: 1 }}>
                <Typography sx={{ fontSize: 9, fontWeight: 700, color: '#1e1e1e' }}>F</Typography>
              </Box>
              <Typography variant="caption" sx={{ color: '#cccccc', fontSize: '0.75rem' }}>{fn.replace('def ', '')}()</Typography>
            </ListItemButton>
          ))}
          {classMatches.length === 0 && functionMatches.length === 0 && (
            <Typography variant="caption" sx={{ color: '#606060', fontSize: '0.65rem', pl: 3, display: 'block', py: 0.5 }}>No symbols in this file</Typography>
          )}
        </Collapse>
      </Box>
    </Box>
  );
};

// ─── Search Sidebar ────────────────────────────────────────────────
const SearchSidebar = ({ codeDraft }: { codeDraft: string }) => {
  const [searchText, setSearchText] = useState('');
  const [replaceText, setReplaceText] = useState('');
  const [showReplace, setShowReplace] = useState(false);
  const matches = searchText
    ? codeDraft.split('\n').reduce<Array<{ line: number; text: string }>>((acc, line, idx) => {
      if (line.toLowerCase().includes(searchText.toLowerCase())) {
        acc.push({ line: idx + 1, text: line.trim() });
      }
      return acc;
    }, [])
    : [];

  return (
    <Box sx={{ width: '100%', overflow: 'auto', height: '100%' }}>
      <Box sx={{ px: 2, py: 1 }}>
        <Typography variant="caption" sx={{ color: '#bbbbbb', fontWeight: 600, textTransform: 'uppercase', letterSpacing: 1, fontSize: '0.65rem' }}>
          Search
        </Typography>
      </Box>
      <Box sx={{ px: 1.5, pb: 1 }}>
        <TextField
          size="small"
          fullWidth
          placeholder="Search"
          value={searchText}
          onChange={(e) => setSearchText(e.target.value)}
          InputProps={{
            startAdornment: (
              <InputAdornment position="start">
                <SearchIcon sx={{ fontSize: 16, color: '#858585' }} />
              </InputAdornment>
            ),
          }}
          sx={{
            mb: 0.5,
            '& .MuiOutlinedInput-root': {
              bgcolor: '#3c3c3c',
              color: '#cccccc',
              fontSize: '0.8rem',
              height: 28,
              '& fieldset': { borderColor: '#5a5a5a' },
              '&:hover fieldset': { borderColor: '#6366f1' },
              '&.Mui-focused fieldset': { borderColor: '#6366f1' },
            },
          }}
        />
        {showReplace && (
          <TextField
            size="small"
            fullWidth
            placeholder="Replace"
            value={replaceText}
            onChange={(e) => setReplaceText(e.target.value)}
            sx={{
              mb: 0.5,
              '& .MuiOutlinedInput-root': {
                bgcolor: '#3c3c3c',
                color: '#cccccc',
                fontSize: '0.8rem',
                height: 28,
                '& fieldset': { borderColor: '#5a5a5a' },
              },
            }}
          />
        )}
        <Typography
          variant="caption"
          sx={{ color: '#6366f1', cursor: 'pointer', fontSize: '0.7rem', '&:hover': { textDecoration: 'underline' } }}
          onClick={() => setShowReplace(!showReplace)}
        >
          {showReplace ? 'Hide Replace' : 'Replace...'}
        </Typography>
      </Box>
      {searchText && (
        <Box sx={{ px: 1.5 }}>
          <Typography variant="caption" sx={{ color: '#bbbbbb', fontSize: '0.7rem' }}>
            {matches.length} results in 1 file
          </Typography>
          <Box sx={{ mt: 0.5 }}>
            {matches.slice(0, 50).map((m, i) => (
              <Box
                key={i}
                sx={{
                  py: 0.3,
                  px: 1,
                  borderRadius: 0.5,
                  cursor: 'pointer',
                  '&:hover': { bgcolor: 'rgba(255,255,255,0.05)' },
                }}
              >
                <Typography variant="caption" sx={{ color: '#808080', fontSize: '0.65rem', mr: 1 }}>
                  L{m.line}
                </Typography>
                <Typography
                  variant="caption"
                  sx={{
                    color: '#cccccc',
                    fontSize: '0.7rem',
                    overflow: 'hidden',
                    textOverflow: 'ellipsis',
                    whiteSpace: 'nowrap',
                    display: 'inline',
                  }}
                >
                  {m.text.substring(0, 60)}
                </Typography>
              </Box>
            ))}
          </Box>
        </Box>
      )}
    </Box>
  );
};

// ─── Main KR Elixir Editor Component ───────────────────────────────
const KRElixirEditor: React.FC<KRElixirEditorProps> = ({
  code,
  codeDraft,
  codeDirty,
  codeSaving,
  codeTestRunning,
  codeTestTab,
  codeTestOutput,
  codeTestError,
  testInputJson,
  terminalHistory,
  projectFiles,
  onCodeChange,
  onProjectFileChange,
  onSave,
  onReset,
  onRunTest,
  onCheckSyntax,
  onCopy,
  onTestInputChange,
  onTestTabChange,
  onBack,
  onContinue,
}) => {
  const [activeSidebarPanel, setActiveSidebarPanel] = useState<'explorer' | 'search' | 'git' | 'debug' | 'extensions' | null>('explorer');
  const [showCommandPalette, setShowCommandPalette] = useState(false);
  const [commandSearch, setCommandSearch] = useState('');
  const [showBottomPanel, setShowBottomPanel] = useState(true);
  const [bottomPanelHeight, setBottomPanelHeight] = useState(250);
  const commandPaletteRef = useRef<HTMLInputElement>(null);
  const editorRef = useRef<any>(null);

  // Multi-file editing state
  const [activeFile, setActiveFile] = useState<string>('agent.py');
  const [openFiles, setOpenFiles] = useState<string[]>(['agent.py']);

  // Derived: get the content for the currently active file
  const activeFileContent = activeFile === 'agent.py' ? codeDraft : (projectFiles[activeFile] || '');
  const activeFileLanguage = getEditorLanguage(activeFile);

  const handleFileSelect = useCallback((filename: string) => {
    setActiveFile(filename);
    setOpenFiles(prev => prev.includes(filename) ? prev : [...prev, filename]);
  }, []);

  const handleCloseTab = useCallback((filename: string, e?: React.MouseEvent) => {
    if (e) e.stopPropagation();
    if (filename === 'agent.py' && openFiles.length === 1) return;
    setOpenFiles(prev => {
      const next = prev.filter(f => f !== filename);
      if (next.length === 0) next.push('agent.py');
      if (activeFile === filename) {
        setActiveFile(next[Math.max(0, prev.indexOf(filename) - 1)] || next[0]);
      }
      return next;
    });
  }, [activeFile, openFiles]);

  const handleEditorChange = useCallback((value: string | undefined) => {
    const val = value ?? '';
    if (activeFile === 'agent.py') {
      onCodeChange(val);
    } else {
      onProjectFileChange(activeFile, val);
    }
  }, [activeFile, onCodeChange, onProjectFileChange]);

  // Keyboard shortcut handler
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      // Ctrl+Shift+P – Command Palette
      if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key === 'P') {
        e.preventDefault();
        setShowCommandPalette((v) => !v);
      }
      // Ctrl+S – Save
      if ((e.ctrlKey || e.metaKey) && e.key === 's' && !e.shiftKey) {
        e.preventDefault();
        if (codeDirty) onSave();
      }
      // Ctrl+B – Toggle sidebar
      if ((e.ctrlKey || e.metaKey) && e.key === 'b') {
        e.preventDefault();
        setActiveSidebarPanel((v) => (v ? null : 'explorer'));
      }
      // Ctrl+` – Toggle terminal
      if ((e.ctrlKey || e.metaKey) && e.key === '`') {
        e.preventDefault();
        setShowBottomPanel((v) => !v);
      }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, [codeDirty, onSave]);

  useEffect(() => {
    if (showCommandPalette && commandPaletteRef.current) {
      commandPaletteRef.current.focus();
    }
  }, [showCommandPalette]);

  const handleEditorDidMount = (editor: any) => {
    editorRef.current = editor;
  };

  // Command palette commands
  const commands = [
    { label: 'Save File', shortcut: 'Ctrl+S', action: () => { if (codeDirty) onSave(); setShowCommandPalette(false); } },
    { label: 'Run Test', shortcut: 'F5', action: () => { onRunTest(); setShowCommandPalette(false); } },
    { label: 'Check Syntax', shortcut: '', action: () => { onCheckSyntax(); setShowCommandPalette(false); } },
    { label: 'Copy Code', shortcut: 'Ctrl+C', action: () => { onCopy(); setShowCommandPalette(false); } },
    { label: 'Reset Changes', shortcut: '', action: () => { onReset(); setShowCommandPalette(false); } },
    { label: 'Toggle Sidebar', shortcut: 'Ctrl+B', action: () => { setActiveSidebarPanel((v) => (v ? null : 'explorer')); setShowCommandPalette(false); } },
    { label: 'Toggle Terminal', shortcut: 'Ctrl+`', action: () => { setShowBottomPanel((v) => !v); setShowCommandPalette(false); } },
    { label: 'Format Document', shortcut: 'Shift+Alt+F', action: () => { setShowCommandPalette(false); } },
    { label: 'Go to Line', shortcut: 'Ctrl+G', action: () => { setShowCommandPalette(false); } },
    { label: 'Continue to Validation', shortcut: '', action: () => { onContinue(); setShowCommandPalette(false); } },
  ];

  const filteredCommands = commandSearch
    ? commands.filter((c) => c.label.toLowerCase().includes(commandSearch.toLowerCase()))
    : commands;

  const lineCount = activeFileContent.split('\n').length;
  const errorCount = codeTestError ? 1 : 0;
  const warningCount = 0;

  if (!code) {
    return (
      <Box sx={{
        background: '#1e1e1e',
        borderRadius: 2,
        overflow: 'hidden',
        border: '1px solid rgba(99, 102, 241, 0.2)',
      }}>
        {/* Title bar even in empty state */}
        <Box sx={{
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          background: '#323233', height: 30, gap: 1,
        }}>
          <KRElixirLogo size={16} />
          <Typography variant="caption" sx={{ color: '#cccccc', fontFamily: "'Segoe UI', sans-serif", fontSize: '0.75rem' }}>
            KR Elixir Editor
          </Typography>
        </Box>
        <Box sx={{ p: 6, textAlign: 'center', minHeight: 300, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: 2 }}>
          <Box sx={{ position: 'relative', mb: 1 }}>
            <KRElixirLogo size={72} />
            <Box sx={{ position: 'absolute', bottom: -4, right: -8, background: 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)', borderRadius: '6px', px: 0.8, py: 0.2 }}>
              <Typography sx={{ fontSize: '0.5rem', color: '#fff', fontWeight: 700, letterSpacing: 0.5 }}>AI</Typography>
            </Box>
          </Box>
          <Typography variant="h6" sx={{ color: '#e8e8e8', fontWeight: 600, background: 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)', WebkitBackgroundClip: 'text', WebkitTextFillColor: 'transparent' }}>
            KR Elixir Editor
          </Typography>
          <Typography variant="body2" sx={{ color: '#808080', maxWidth: 440, lineHeight: 1.7 }}>
            Generate code in Step 1 to start editing. Powered by <strong style={{ color: '#667eea' }}>Codeium AI</strong> — get intelligent autocomplete, syntax highlighting, multi-file context awareness, and a full VS Code-like experience.
          </Typography>
          <Box sx={{ display: 'flex', gap: 2, mt: 2 }}>
            <Chip label="Ctrl+Shift+P  Command Palette" sx={{ color: '#808080', bgcolor: '#2d2d2d', fontSize: '0.7rem' }} />
            <Chip label="Ctrl+S  Save" sx={{ color: '#808080', bgcolor: '#2d2d2d', fontSize: '0.7rem' }} />
            <Chip label="Ctrl+B  Toggle Sidebar" sx={{ color: '#808080', bgcolor: '#2d2d2d', fontSize: '0.7rem' }} />
          </Box>
        </Box>
      </Box>
    );
  }

  return (
    <Box
      sx={{
        display: 'flex',
        flexDirection: 'column',
        height: '82vh',
        borderRadius: 2,
        overflow: 'hidden',
        border: '1px solid #3c3c3c',
        boxShadow: '0 8px 32px rgba(0,0,0,0.4)',
        position: 'relative',
      }}
    >
      {/* ══════════ Command Palette Overlay ══════════ */}
      {showCommandPalette && (
        <Box
          sx={{
            position: 'absolute',
            top: 30,
            left: '50%',
            transform: 'translateX(-50%)',
            width: 500,
            zIndex: 1000,
            bgcolor: '#252526',
            border: '1px solid #6366f1',
            borderRadius: 1,
            boxShadow: '0 8px 32px rgba(0,0,0,0.6)',
            overflow: 'hidden',
          }}
          onClick={(e) => e.stopPropagation()}
        >
          <TextField
            fullWidth
            size="small"
            placeholder="> Type a command..."
            value={commandSearch}
            onChange={(e) => setCommandSearch(e.target.value)}
            inputRef={commandPaletteRef}
            onKeyDown={(e) => {
              if (e.key === 'Escape') setShowCommandPalette(false);
              if (e.key === 'Enter' && filteredCommands.length > 0) filteredCommands[0].action();
            }}
            sx={{
              '& .MuiOutlinedInput-root': {
                bgcolor: '#3c3c3c',
                color: '#cccccc',
                fontSize: '0.85rem',
                borderRadius: 0,
                '& fieldset': { border: 'none' },
              },
            }}
          />
          <Box sx={{ maxHeight: 300, overflow: 'auto' }}>
            {filteredCommands.map((cmd, idx) => (
              <Box
                key={idx}
                onClick={cmd.action}
                sx={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  px: 2,
                  py: 0.8,
                  cursor: 'pointer',
                  '&:hover': { bgcolor: 'rgba(99, 102, 241, 0.2)' },
                }}
              >
                <Typography variant="body2" sx={{ color: '#cccccc', fontSize: '0.8rem' }}>
                  {cmd.label}
                </Typography>
                {cmd.shortcut && (
                  <Typography variant="caption" sx={{ color: '#808080', fontSize: '0.7rem', bgcolor: '#3c3c3c', px: 0.8, py: 0.2, borderRadius: 0.5 }}>
                    {cmd.shortcut}
                  </Typography>
                )}
              </Box>
            ))}
          </Box>
        </Box>
      )}
      {showCommandPalette && (
        <Box
          sx={{ position: 'absolute', inset: 0, zIndex: 999, bgcolor: 'rgba(0,0,0,0.3)' }}
          onClick={() => setShowCommandPalette(false)}
        />
      )}

      {/* ══════════ Title Bar ══════════ */}
      <Box
        sx={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          background: '#323233',
          height: 30,
          px: 1,
          userSelect: 'none',
          flexShrink: 0,
        }}
      >
        {/* Left: Window controls + Logo */}
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
          <Box sx={{ display: 'flex', gap: 0.5, mr: 1 }}>
            <Box sx={{ width: 12, height: 12, borderRadius: '50%', bgcolor: '#ff5f56', cursor: 'pointer', '&:hover': { opacity: 0.8 } }} />
            <Box sx={{ width: 12, height: 12, borderRadius: '50%', bgcolor: '#ffbd2e', cursor: 'pointer', '&:hover': { opacity: 0.8 } }} />
            <Box sx={{ width: 12, height: 12, borderRadius: '50%', bgcolor: '#27ca40', cursor: 'pointer', '&:hover': { opacity: 0.8 } }} />
          </Box>
          <KRElixirLogo size={16} />
          <Typography variant="caption" sx={{ color: '#999', fontSize: '0.7rem', fontFamily: "'Segoe UI', sans-serif" }}>
            File
          </Typography>
          <Typography variant="caption" sx={{ color: '#999', fontSize: '0.7rem', fontFamily: "'Segoe UI', sans-serif" }}>
            Edit
          </Typography>
          <Typography variant="caption" sx={{ color: '#999', fontSize: '0.7rem', fontFamily: "'Segoe UI', sans-serif" }}>
            View
          </Typography>
          <Typography variant="caption" sx={{ color: '#999', fontSize: '0.7rem', fontFamily: "'Segoe UI', sans-serif" }}>
            Run
          </Typography>
          <Typography variant="caption" sx={{ color: '#999', fontSize: '0.7rem', fontFamily: "'Segoe UI', sans-serif" }}>
            Terminal
          </Typography>
        </Box>

        {/* Center: File Title */}
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5 }}>
          <Typography variant="caption" sx={{ color: '#cccccc', fontFamily: "'Segoe UI', sans-serif", fontSize: '0.75rem' }}>
            {codeDirty && '● '}{activeFile} — KR Elixir Editor
          </Typography>
        </Box>

        {/* Right: Status + AI badge */}
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5 }}>
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5, background: 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)', borderRadius: '4px', px: 0.8, py: 0.15 }}>
            <Box sx={{ width: 5, height: 5, borderRadius: '50%', bgcolor: '#34d399', boxShadow: '0 0 4px #34d399' }} />
            <Typography variant="caption" sx={{ color: '#fff', fontSize: '0.55rem', fontWeight: 700, letterSpacing: 0.5 }}>CODEIUM AI</Typography>
          </Box>
          <Chip
            size="small"
            label={codeDirty ? 'Modified' : 'Saved'}
            sx={{
              height: 18,
              bgcolor: codeDirty ? 'rgba(251, 191, 36, 0.2)' : 'rgba(52, 211, 153, 0.2)',
              color: codeDirty ? '#fbbf24' : '#34d399',
              fontSize: '0.6rem',
            }}
          />
        </Box>
      </Box>

      {/* ══════════ Main Content Area ══════════ */}
      <Box sx={{ display: 'flex', flex: 1, overflow: 'hidden' }}>
        {/* ─── Activity Bar ─── */}
        <Box
          sx={{
            width: 48,
            background: '#333333',
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'space-between',
            py: 0.5,
            flexShrink: 0,
          }}
        >
          <Box sx={{ display: 'flex', flexDirection: 'column' }}>
            <ActivityBarIcon icon={<FolderOpenIcon sx={{ fontSize: 22 }} />} label="Explorer (Ctrl+Shift+E)" active={activeSidebarPanel === 'explorer'} onClick={() => setActiveSidebarPanel(activeSidebarPanel === 'explorer' ? null : 'explorer')} />
            <ActivityBarIcon icon={<SearchIcon sx={{ fontSize: 22 }} />} label="Search (Ctrl+Shift+F)" active={activeSidebarPanel === 'search'} onClick={() => setActiveSidebarPanel(activeSidebarPanel === 'search' ? null : 'search')} />
            <ActivityBarIcon icon={<AccountTreeIcon sx={{ fontSize: 22 }} />} label="Source Control" active={activeSidebarPanel === 'git'} onClick={() => setActiveSidebarPanel(activeSidebarPanel === 'git' ? null : 'git')} badge={codeDirty ? 1 : 0} />
            <ActivityBarIcon icon={<BugReportIcon sx={{ fontSize: 22 }} />} label="Run and Debug (Ctrl+Shift+D)" active={activeSidebarPanel === 'debug'} onClick={() => setActiveSidebarPanel(activeSidebarPanel === 'debug' ? null : 'debug')} />
            <ActivityBarIcon icon={<ExtensionIcon sx={{ fontSize: 22 }} />} label="Extensions (Ctrl+Shift+X)" active={activeSidebarPanel === 'extensions'} onClick={() => setActiveSidebarPanel(activeSidebarPanel === 'extensions' ? null : 'extensions')} />
          </Box>
          <Box sx={{ display: 'flex', flexDirection: 'column' }}>
            <ActivityBarIcon icon={<SettingsIcon sx={{ fontSize: 22 }} />} label="Settings" onClick={() => setShowCommandPalette(true)} />
          </Box>
        </Box>

        {/* ─── Sidebar Panel ─── */}
        {activeSidebarPanel && (
          <Box
            sx={{
              width: 220,
              background: '#252526',
              borderRight: '1px solid #3c3c3c',
              overflow: 'hidden',
              flexShrink: 0,
              display: 'flex',
              flexDirection: 'column',
            }}
          >
            {activeSidebarPanel === 'explorer' && <ExplorerSidebar codeDraft={codeDraft} projectFiles={projectFiles} activeFile={activeFile} openFiles={openFiles} onFileSelect={handleFileSelect} />}
            {activeSidebarPanel === 'search' && <SearchSidebar codeDraft={codeDraft} />}
            {activeSidebarPanel === 'git' && (
              <Box sx={{ p: 2 }}>
                <Typography variant="caption" sx={{ color: '#bbbbbb', fontWeight: 600, textTransform: 'uppercase', letterSpacing: 1, fontSize: '0.65rem' }}>
                  Source Control
                </Typography>
                <Box sx={{ mt: 2 }}>
                  {codeDirty ? (
                    <Box>
                      <Typography variant="caption" sx={{ color: '#cccccc', fontSize: '0.75rem', display: 'block', mb: 1 }}>Changes (1)</Typography>
                      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, py: 0.5, px: 1, borderRadius: 0.5, '&:hover': { bgcolor: 'rgba(255,255,255,0.05)' } }}>
                        <Typography variant="caption" sx={{ color: '#e2b93d', fontWeight: 700, fontSize: '0.7rem' }}>M</Typography>
                        <Typography variant="caption" sx={{ color: '#cccccc', fontSize: '0.75rem' }}>agent.py</Typography>
                      </Box>
                    </Box>
                  ) : (
                    <Typography variant="caption" sx={{ color: '#808080', fontSize: '0.75rem' }}>No changes detected</Typography>
                  )}
                </Box>
              </Box>
            )}
            {activeSidebarPanel === 'debug' && (
              <Box sx={{ p: 2 }}>
                <Typography variant="caption" sx={{ color: '#bbbbbb', fontWeight: 600, textTransform: 'uppercase', letterSpacing: 1, fontSize: '0.65rem' }}>
                  Run and Debug
                </Typography>
                <Box sx={{ mt: 2 }}>
                  <Button
                    fullWidth
                    size="small"
                    variant="contained"
                    startIcon={<PlayIcon />}
                    onClick={onRunTest}
                    disabled={codeTestRunning}
                    sx={{
                      background: 'linear-gradient(135deg, #10b981 0%, #059669 100%)',
                      fontSize: '0.75rem',
                      textTransform: 'none',
                    }}
                  >
                    {codeTestRunning ? 'Running...' : 'Run Agent Test'}
                  </Button>
                  <Button
                    fullWidth
                    size="small"
                    variant="outlined"
                    onClick={onCheckSyntax}
                    sx={{ mt: 1, color: '#818cf8', borderColor: '#818cf8', fontSize: '0.75rem', textTransform: 'none' }}
                  >
                    Check Syntax
                  </Button>
                </Box>
              </Box>
            )}
            {activeSidebarPanel === 'extensions' && (
              <Box sx={{ p: 2 }}>
                <Typography variant="caption" sx={{ color: '#bbbbbb', fontWeight: 600, textTransform: 'uppercase', letterSpacing: 1, fontSize: '0.65rem' }}>
                  Extensions
                </Typography>
                <Box sx={{ mt: 2 }}>
                  {['Python', 'Pylance', 'Docker', 'GitLens', 'AI Assistant'].map((ext) => (
                    <Box key={ext} sx={{ display: 'flex', alignItems: 'center', gap: 1, py: 0.8, px: 0.5, borderRadius: 0.5, '&:hover': { bgcolor: 'rgba(255,255,255,0.05)' } }}>
                      <Box sx={{ width: 24, height: 24, borderRadius: '4px', bgcolor: '#3c3c3c', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                        <ExtensionIcon sx={{ fontSize: 14, color: '#6366f1' }} />
                      </Box>
                      <Box>
                        <Typography variant="caption" sx={{ color: '#cccccc', fontSize: '0.75rem', display: 'block', fontWeight: 500 }}>{ext}</Typography>
                        <Typography variant="caption" sx={{ color: '#808080', fontSize: '0.6rem' }}>Installed</Typography>
                      </Box>
                    </Box>
                  ))}
                </Box>
              </Box>
            )}
          </Box>
        )}

        {/* ─── Editor Area (Main + Bottom Panel) ─── */}
        <Box sx={{ flex: 1, display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
          {/* Toolbar / Menu Bar */}
          <Box
            sx={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              px: 1,
              py: 0.5,
              background: '#252526',
              borderBottom: '1px solid #3c3c3c',
              flexWrap: 'wrap',
              gap: 0.5,
              minHeight: 36,
            }}
          >
            <Box sx={{ display: 'flex', gap: 0.5, alignItems: 'center' }}>
              <Tooltip title="Copy (Ctrl+C)">
                <IconButton size="small" onClick={onCopy} disabled={!codeDraft.trim()} sx={{ color: '#cccccc', '&:hover': { bgcolor: 'rgba(255,255,255,0.08)' } }}>
                  <CopyIcon sx={{ fontSize: 16 }} />
                </IconButton>
              </Tooltip>
              <Divider orientation="vertical" flexItem sx={{ bgcolor: '#3c3c3c', mx: 0.5 }} />
              <Button
                size="small"
                variant="contained"
                startIcon={<PlayIcon sx={{ fontSize: 14 }} />}
                onClick={onRunTest}
                disabled={codeTestRunning || !codeDraft.trim()}
                sx={{
                  background: 'linear-gradient(135deg, #10b981 0%, #059669 100%)',
                  '&:hover': { background: 'linear-gradient(135deg, #059669 0%, #047857 100%)' },
                  fontSize: '0.7rem',
                  textTransform: 'none',
                  height: 26,
                  px: 1.5,
                }}
              >
                {codeTestRunning ? 'Running...' : '▶ Run'}
              </Button>
              <Button
                size="small"
                variant="outlined"
                onClick={onCheckSyntax}
                sx={{
                  color: '#818cf8',
                  borderColor: 'rgba(129, 140, 248, 0.4)',
                  '&:hover': { bgcolor: 'rgba(129, 140, 248, 0.08)', borderColor: '#818cf8' },
                  fontSize: '0.7rem',
                  textTransform: 'none',
                  height: 26,
                  px: 1.5,
                }}
              >
                Syntax Check
              </Button>
              <Divider orientation="vertical" flexItem sx={{ bgcolor: '#3c3c3c', mx: 0.5 }} />
              <Tooltip title="Command Palette (Ctrl+Shift+P)">
                <IconButton size="small" onClick={() => setShowCommandPalette(true)} sx={{ color: '#858585', '&:hover': { color: '#cccccc', bgcolor: 'rgba(255,255,255,0.08)' } }}>
                  <CommandIcon sx={{ fontSize: 16 }} />
                </IconButton>
              </Tooltip>
            </Box>
            <Box sx={{ display: 'flex', gap: 0.5, flexWrap: 'wrap', alignItems: 'center' }}>
              <Button
                size="small"
                variant="outlined"
                onClick={onReset}
                disabled={!codeDirty}
                sx={{ color: '#f87171', borderColor: 'rgba(248, 113, 113, 0.4)', fontSize: '0.7rem', textTransform: 'none', height: 26, px: 1.5 }}
              >
                Reset
              </Button>
              <Button
                size="small"
                variant="contained"
                onClick={onSave}
                disabled={codeSaving || !codeDirty}
                startIcon={codeSaving ? <CircularProgress size={12} color="inherit" /> : <SaveIcon sx={{ fontSize: 14 }} />}
                sx={{
                  background: codeDirty ? 'linear-gradient(135deg, #6366f1 0%, #8b5cf6 100%)' : '#3c3c3c',
                  '&:hover': { background: 'linear-gradient(135deg, #4f46e5 0%, #7c3aed 100%)' },
                  fontSize: '0.7rem',
                  textTransform: 'none',
                  height: 26,
                  px: 1.5,
                }}
              >
                {codeSaving ? 'Saving…' : 'Save'}
              </Button>
            </Box>
          </Box>

          {/* Tabs Bar */}
          <Box
            sx={{
              display: 'flex',
              alignItems: 'center',
              background: '#252526',
              borderBottom: '1px solid #3c3c3c',
              minHeight: 34,
              overflow: 'auto',
              '&::-webkit-scrollbar': { height: 0 },
            }}
          >
            {openFiles.map((f) => (
              <Box
                key={f}
                onClick={() => setActiveFile(f)}
                sx={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 0.8,
                  px: 1.5,
                  py: 0.5,
                  background: f === activeFile ? '#1e1e1e' : 'transparent',
                  borderRight: '1px solid #3c3c3c',
                  borderTop: f === activeFile ? '1px solid #6366f1' : '1px solid transparent',
                  minHeight: 34,
                  cursor: 'pointer',
                  '&:hover': { bgcolor: f === activeFile ? '#1e1e1e' : 'rgba(255,255,255,0.04)' },
                  flexShrink: 0,
                }}
              >
                {getFileIcon(f)}
                <Typography variant="caption" sx={{ color: f === activeFile ? '#ffffff' : '#999999', fontSize: '0.75rem' }}>
                  {f}
                </Typography>
                {f === activeFile && codeDirty && f === 'agent.py' && (
                  <Box sx={{ width: 8, height: 8, borderRadius: '50%', bgcolor: '#ffffff', ml: 0.5 }} />
                )}
                {openFiles.length > 1 && (
                  <IconButton
                    size="small"
                    onClick={(e) => handleCloseTab(f, e)}
                    sx={{ p: 0.2, ml: 0.3, color: '#808080', '&:hover': { color: '#ffffff', bgcolor: 'rgba(255,255,255,0.1)' } }}
                  >
                    <CloseIcon sx={{ fontSize: 12 }} />
                  </IconButton>
                )}
              </Box>
            ))}
          </Box>

          {/* Breadcrumbs */}
          <Box
            sx={{
              display: 'flex',
              alignItems: 'center',
              gap: 0.5,
              px: 1.5,
              py: 0.3,
              background: '#1e1e1e',
              borderBottom: '1px solid #2d2d2d',
              minHeight: 22,
            }}
          >
            <Typography variant="caption" sx={{ color: '#909090', fontSize: '0.7rem' }}>project</Typography>
            <ChevronRightIcon sx={{ fontSize: 12, color: '#606060' }} />
            <Typography variant="caption" sx={{ color: '#cccccc', fontSize: '0.7rem' }}>{activeFile}</Typography>
          </Box>

          {/* Editor + Bottom Panel Split */}
          <Box sx={{ flex: 1, display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
            {/* Codeium AI Editor */}
            <Box sx={{ flex: 1, overflow: 'hidden' }}>
              <CodeiumEditor
                height="100%"
                language={activeFileLanguage}
                theme="vs-dark"
                value={activeFileContent}
                onChange={handleEditorChange}
                onMount={handleEditorDidMount}
                otherDocuments={
                  Object.entries(projectFiles)
                    .filter(([name]) => name !== activeFile)
                    .slice(0, 10)
                    .map(([name, text]) => new Document({
                      absolutePath: `/project/${name}`,
                      relativePath: name,
                      text,
                      editorLanguage: getEditorLanguage(name),
                      language: getCodeiumLanguage(name),
                    }))
                }
                options={{
                  minimap: { enabled: true, scale: 0.75, renderCharacters: false },
                  fontSize: 14,
                  fontFamily: "'Fira Code', 'JetBrains Mono', 'Cascadia Code', 'Consolas', monospace",
                  fontLigatures: true,
                  scrollBeyondLastLine: false,
                  automaticLayout: true,
                  lineNumbers: 'on',
                  renderLineHighlight: 'all',
                  cursorBlinking: 'smooth',
                  cursorSmoothCaretAnimation: 'on',
                  smoothScrolling: true,
                  padding: { top: 10 },
                  bracketPairColorization: { enabled: true },
                  guides: { bracketPairs: true, indentation: true },
                  suggest: { showMethods: true, showFunctions: true, showClasses: true, showVariables: true },
                  parameterHints: { enabled: true },
                  quickSuggestions: { other: true, comments: false, strings: false },
                  wordWrap: 'off',
                  rulers: [80, 120],
                  renderWhitespace: 'selection',
                  colorDecorators: true,
                  stickyScroll: { enabled: true },
                  inlayHints: { enabled: 'on' as any },
                  find: { addExtraSpaceOnTop: false, autoFindInSelection: 'multiline', seedSearchStringFromSelection: 'selection' },
                }}
              />
            </Box>

            {/* Bottom Panel (Terminal/Output) */}
            {showBottomPanel && (
              <Box
                sx={{
                  height: bottomPanelHeight,
                  borderTop: '1px solid #3c3c3c',
                  display: 'flex',
                  flexDirection: 'column',
                  flexShrink: 0,
                }}
              >
                {/* Panel Tab Bar */}
                <Box
                  sx={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    background: '#252526',
                    borderBottom: '1px solid #3c3c3c',
                    px: 1,
                    minHeight: 34,
                  }}
                >
                  <Tabs
                    value={codeTestTab}
                    onChange={(_, v) => onTestTabChange(v)}
                    sx={{
                      minHeight: 34,
                      '& .MuiTab-root': {
                        color: '#808080',
                        minHeight: 34,
                        fontSize: '0.72rem',
                        textTransform: 'none',
                        px: 1.5,
                        '&.Mui-selected': { color: '#cccccc' },
                      },
                      '& .MuiTabs-indicator': { bgcolor: '#6366f1', height: 2 },
                    }}
                  >
                    <Tab value="editor" icon={<DataObjectIcon sx={{ fontSize: 14 }} />} iconPosition="start" label="Test Input" />
                    <Tab value="output" icon={<DescriptionIcon sx={{ fontSize: 14 }} />} iconPosition="start" label="Output" />
                    <Tab
                      value="terminal"
                      icon={<TerminalIcon sx={{ fontSize: 14 }} />}
                      iconPosition="start"
                      label="Terminal"
                    />
                  </Tabs>
                  <Box sx={{ display: 'flex', gap: 0.5 }}>
                    <Tooltip title="Toggle Panel (Ctrl+`)">
                      <IconButton size="small" onClick={() => setShowBottomPanel(false)} sx={{ color: '#808080', '&:hover': { color: '#cccccc' } }}>
                        <CloseIcon sx={{ fontSize: 14 }} />
                      </IconButton>
                    </Tooltip>
                  </Box>
                </Box>

                {/* Panel Content */}
                <Box sx={{ flex: 1, overflow: 'auto', background: '#1e1e1e' }}>
                  {/* Test Input Tab */}
                  {codeTestTab === 'editor' && (
                    <Box sx={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
                      <Box sx={{ flex: 1, p: 1 }}>
                        <CodeiumEditor
                          height="100%"
                          language="json"
                          theme="vs-dark"
                          value={testInputJson}
                          onChange={(v: string | undefined) => onTestInputChange(v || '')}
                          options={{
                            minimap: { enabled: false },
                            fontSize: 13,
                            fontFamily: "'Fira Code', 'JetBrains Mono', 'Consolas', monospace",
                            lineNumbers: 'off',
                            scrollBeyondLastLine: false,
                            automaticLayout: true,
                          }}
                        />
                      </Box>
                      <Box sx={{ p: 1, borderTop: '1px solid #3c3c3c' }}>
                        <Button
                          fullWidth
                          size="small"
                          variant="contained"
                          startIcon={<PlayIcon sx={{ fontSize: 14 }} />}
                          onClick={onRunTest}
                          disabled={codeTestRunning}
                          sx={{
                            background: 'linear-gradient(135deg, #10b981 0%, #059669 100%)',
                            '&:hover': { background: 'linear-gradient(135deg, #059669 0%, #047857 100%)' },
                            fontSize: '0.75rem',
                            textTransform: 'none',
                            height: 30,
                          }}
                        >
                          {codeTestRunning ? 'Running Test...' : '▶ Run Test'}
                        </Button>
                      </Box>
                    </Box>
                  )}

                  {/* Output Tab */}
                  {codeTestTab === 'output' && (
                    <Box sx={{ p: 2, overflow: 'auto', height: '100%' }}>
                      {codeTestRunning && (
                        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 2 }}>
                          <CircularProgress size={16} sx={{ color: '#10b981' }} />
                          <Typography variant="body2" sx={{ color: '#10b981' }}>Running...</Typography>
                        </Box>
                      )}
                      {codeTestOutput && (
                        <Box sx={{ p: 1.5, borderRadius: 0.5, bgcolor: 'rgba(52, 211, 153, 0.08)', border: '1px solid rgba(52, 211, 153, 0.2)', fontFamily: "'Fira Code', monospace", fontSize: '0.8rem', color: '#34d399', whiteSpace: 'pre-wrap' }}>
                          {codeTestOutput}
                        </Box>
                      )}
                      {codeTestError && (
                        <Box sx={{ p: 1.5, borderRadius: 0.5, bgcolor: 'rgba(248, 113, 113, 0.08)', border: '1px solid rgba(248, 113, 113, 0.2)', fontFamily: "'Fira Code', monospace", fontSize: '0.8rem', color: '#f87171', whiteSpace: 'pre-wrap' }}>
                          {codeTestError}
                        </Box>
                      )}
                      {!codeTestOutput && !codeTestError && !codeTestRunning && (
                        <Typography variant="body2" sx={{ color: '#606060', fontStyle: 'italic', fontSize: '0.8rem' }}>
                          Click "▶ Run" to execute the code and see output here.
                        </Typography>
                      )}
                    </Box>
                  )}

                  {/* Terminal Tab */}
                  {codeTestTab === 'terminal' && (
                    <Box sx={{ p: 1, fontFamily: "'Fira Code', monospace", fontSize: '0.78rem', height: '100%', overflow: 'auto', background: '#0d1117' }}>
                      {terminalHistory.length === 0 ? (
                        <Typography sx={{ color: '#606060', p: 1, fontFamily: "'Fira Code', monospace", fontSize: '0.78rem' }}>
                          KR Elixir Terminal — Ready
                        </Typography>
                      ) : (
                        terminalHistory.map((entry, idx) => (
                          <Box key={idx} sx={{ py: 0.3, px: 1 }}>
                            <Typography
                              component="pre"
                              sx={{
                                m: 0,
                                fontFamily: "'Fira Code', monospace",
                                fontSize: '0.78rem',
                                color: entry.type === 'input' ? '#58a6ff' : entry.type === 'error' ? '#f87171' : '#34d399',
                                whiteSpace: 'pre-wrap',
                                wordBreak: 'break-word',
                              }}
                            >
                              {entry.content}
                            </Typography>
                          </Box>
                        ))
                      )}
                    </Box>
                  )}
                </Box>
              </Box>
            )}
          </Box>
        </Box>
      </Box>

      {/* ══════════ Status Bar ══════════ */}
      <Box
        sx={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          height: 24,
          px: 1,
          background: codeDirty ? '#6366f1' : '#16825d',
          flexShrink: 0,
          transition: 'background 0.3s ease',
        }}
      >
        {/* Left side */}
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.5 }}>
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5, cursor: 'pointer', '&:hover': { opacity: 0.8 } }}>
            <AccountTreeIcon sx={{ fontSize: 12, color: '#fff' }} />
            <Typography variant="caption" sx={{ color: '#fff', fontSize: '0.65rem' }}>
              main
            </Typography>
          </Box>
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5 }}>
            <SyncIcon sx={{ fontSize: 12, color: '#fff' }} />
          </Box>
          {errorCount > 0 && (
            <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.3, cursor: 'pointer' }}>
              <ErrorIcon sx={{ fontSize: 12, color: '#fff' }} />
              <Typography variant="caption" sx={{ color: '#fff', fontSize: '0.65rem' }}>{errorCount}</Typography>
            </Box>
          )}
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.3, cursor: 'pointer' }}>
            <WarningIcon sx={{ fontSize: 12, color: '#fff' }} />
            <Typography variant="caption" sx={{ color: '#fff', fontSize: '0.65rem' }}>{warningCount}</Typography>
          </Box>
        </Box>

        {/* Right side */}
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.5 }}>
          <Typography variant="caption" sx={{ color: '#fff', fontSize: '0.65rem', cursor: 'pointer' }}>
            Ln {lineCount}, Col 1
          </Typography>
          <Typography variant="caption" sx={{ color: '#fff', fontSize: '0.65rem', cursor: 'pointer' }}>
            Spaces: 4
          </Typography>
          <Typography variant="caption" sx={{ color: '#fff', fontSize: '0.65rem', cursor: 'pointer' }}>
            UTF-8
          </Typography>
          <Typography variant="caption" sx={{ color: '#fff', fontSize: '0.65rem', cursor: 'pointer' }}>
            {activeFileLanguage.charAt(0).toUpperCase() + activeFileLanguage.slice(1)}
          </Typography>
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5, background: 'linear-gradient(135deg, rgba(102,126,234,0.3) 0%, rgba(118,75,162,0.3) 100%)', borderRadius: '4px', px: 0.8, py: 0.15, cursor: 'pointer', '&:hover': { opacity: 0.9 } }}>
            <Box sx={{ width: 5, height: 5, borderRadius: '50%', bgcolor: '#34d399', boxShadow: '0 0 4px #34d399', animation: 'pulse 2s infinite', '@keyframes pulse': { '0%, 100%': { opacity: 1 }, '50%': { opacity: 0.5 } } }} />
            <Typography variant="caption" sx={{ color: '#fff', fontSize: '0.6rem', fontWeight: 700, letterSpacing: 0.3 }}>
              Codeium AI
            </Typography>
          </Box>
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5, cursor: 'pointer', '&:hover': { opacity: 0.8 } }}>
            <KRElixirLogo size={12} />
            <Typography variant="caption" sx={{ color: '#fff', fontSize: '0.65rem', fontWeight: 600 }}>
              KR Elixir
            </Typography>
          </Box>
        </Box>
      </Box>

      {/* ══════════ Bottom Navigation (Step Navigation) ══════════ */}
      <Box
        sx={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          px: 2,
          py: 1,
          background: '#1e1e1e',
          borderTop: '1px solid #3c3c3c',
          flexShrink: 0,
        }}
      >
        <Typography variant="caption" sx={{ color: '#808080' }}>
          {lineCount} lines • {activeFileContent.length} characters • {activeFile}
        </Typography>
        <Box sx={{ display: 'flex', gap: 1 }}>
          <Button variant="outlined" size="small" onClick={onBack} sx={{ color: '#cccccc', borderColor: '#3c3c3c', fontSize: '0.75rem', textTransform: 'none' }}>
            ← Back to Prompt
          </Button>
          <Button
            variant="contained"
            size="small"
            onClick={onContinue}
            disabled={!code}
            sx={{
              background: 'linear-gradient(135deg, #6366f1 0%, #8b5cf6 100%)',
              '&:hover': { background: 'linear-gradient(135deg, #4f46e5 0%, #7c3aed 100%)' },
              fontSize: '0.75rem',
              textTransform: 'none',
            }}
          >
            Continue to Validation →
          </Button>
        </Box>
      </Box>
    </Box >
  );
};

export default KRElixirEditor;
