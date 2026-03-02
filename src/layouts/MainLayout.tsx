import React, { useState, createContext, useContext, useMemo } from 'react';
// eslint-disable-next-line
import { Outlet, Link, useLocation, useNavigate } from 'react-router-dom';
import {
  Drawer,
  List,
  ListItemButton,
  ListItemIcon,
  ListItemText,
  Box,
  AppBar,
  Toolbar,
  Divider,
  useMediaQuery,
  IconButton,
  Menu,
  MenuItem,
  Badge,
  Typography,
  ListItem,
  ListItemAvatar,
  Avatar,
  Chip,
  Tooltip,
  ThemeProvider,
  createTheme,
  CssBaseline,
  Switch,
  Collapse,
} from '@mui/material';
import MenuIcon from '@mui/icons-material/Menu';
import ChevronLeftIcon from '@mui/icons-material/ChevronLeft';
import ChevronRightIcon from '@mui/icons-material/ChevronRight';
import DescriptionIcon from '@mui/icons-material/Description';
import LibraryBooksIcon from '@mui/icons-material/LibraryBooks';
import CategoryIcon from '@mui/icons-material/Category';
import LinkIcon from '@mui/icons-material/Link';
import AccountCircleIcon from '@mui/icons-material/AccountCircle';
import ExitToAppIcon from '@mui/icons-material/ExitToApp';
import NotificationsNoneIcon from '@mui/icons-material/NotificationsNone';
import CheckCircleIcon from '@mui/icons-material/CheckCircle';
import ErrorIcon from '@mui/icons-material/Error';
import InfoIcon from '@mui/icons-material/Info';
import WarningIcon from '@mui/icons-material/Warning';
import ChatBubbleOutlineIcon from '@mui/icons-material/ChatBubbleOutline';
import TemplateIcon from '@mui/icons-material/Description';
import GavelIcon from '@mui/icons-material/Gavel';
import SmartToyIcon from '@mui/icons-material/SmartToy';
import AccountTreeIcon from '@mui/icons-material/AccountTree';
import ViewListIcon from '@mui/icons-material/ViewList';
import HubIcon from '@mui/icons-material/Hub';
import ExpandLessIcon from '@mui/icons-material/ExpandLess';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import DarkModeIcon from '@mui/icons-material/DarkMode';
import LightModeIcon from '@mui/icons-material/LightMode';
import ChatModal from '../components/ChatModal';
import { notificationsWebSocket } from '../services/websocket';
import styles from './MainLayout.module.css';
import { useDispatch } from 'react-redux';
import { signOut } from 'firebase/auth';
import { auth } from '../services/firebase';
import { setAuthenticated } from '../features/auth/authSlice';

// Enhanced notification interface
interface Notification {
  id: string;
  message: string;
  ts: string;
  type: 'success' | 'error' | 'info' | 'warning';
  title?: string;
  contractId?: string;
  contractName?: string;
  action?: 'view_contract' | 'view_clause' | 'view_connector';
}

// --- Agentic AI section items ---
const agenticAIItems = [
  { label: 'Agent Creation', icon: <SmartToyIcon />, path: '/agents' },
  { label: 'Agents Dictionary', icon: <ViewListIcon />, path: '/agents-list' },
  { label: 'Agentic Workflow Builder', icon: <AccountTreeIcon />, path: '/pipeline-builder' },
  { label: 'Agentic Pipelines', icon: <AccountTreeIcon />, path: '/agentic-pipelines' },
  { label: 'MCP', icon: <HubIcon />, path: '/mcp' },
];

// --- Contract Management section items ---
const contractMgmtItems = [
  { label: 'Contracts', icon: <DescriptionIcon />, path: '/contracts' },
  { label: 'Contract Creation', icon: <ChatBubbleOutlineIcon />, path: '/contract-creation' },
  { label: 'Clauses', icon: <LibraryBooksIcon />, path: '/clauses' },
  { label: 'Taxonomies', icon: <CategoryIcon />, path: '/taxonomies' },
  { label: 'Validation Rules', icon: <GavelIcon />, path: '/validation-rules' },
  { label: 'Connectors', icon: <LinkIcon />, path: '/connectors' },
];

// KR Elixir Technology Logo component - uses the full logo image
const KRELogo = ({ size = 40, compact = false }: { size?: number; compact?: boolean }) => (
  <Box
    component="img"
    src="/kre-logo.svg"
    alt="KR Elixir Technology"
    sx={{
      height: size,
      width: compact ? size : 'auto',
      objectFit: 'contain',
    }}
  />
);

// Galaxy background styles for dark mode
const galaxyBackgroundDark = `
  radial-gradient(ellipse at 20% 80%, rgba(120, 119, 198, 0.15) 0%, transparent 50%),
  radial-gradient(ellipse at 80% 20%, rgba(99, 102, 241, 0.15) 0%, transparent 50%),
  radial-gradient(ellipse at 40% 40%, rgba(139, 92, 246, 0.1) 0%, transparent 40%),
  radial-gradient(ellipse at 60% 60%, rgba(168, 85, 247, 0.1) 0%, transparent 40%),
  linear-gradient(180deg, #0f172a 0%, #1e1b4b 50%, #0f172a 100%)
`;

const galaxyBackgroundLight = `
  radial-gradient(ellipse at 20% 80%, rgba(99, 102, 241, 0.08) 0%, transparent 50%),
  radial-gradient(ellipse at 80% 20%, rgba(139, 92, 246, 0.08) 0%, transparent 50%),
  radial-gradient(ellipse at 40% 40%, rgba(168, 85, 247, 0.05) 0%, transparent 40%),
  linear-gradient(180deg, #f8fafc 0%, #f1f5f9 100%)
`;

// Theme context for dark/light mode - exported for use in child components
export const DarkModeContext = createContext({ darkMode: false, toggleDarkMode: () => { } });
const SIDEBAR_WIDTH = 260;
const SIDEBAR_MINI_WIDTH = 72;

export default function MainLayout() {
  const location = useLocation();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = React.useState(false);
  const [sidebarMini, setSidebarMini] = useState(false);
  const [chatOpen, setChatOpen] = React.useState(false);
  const [agenticOpen, setAgenticOpen] = useState(true);
  const [contractOpen, setContractOpen] = useState(true);
  const [notifAnchorEl, setNotifAnchorEl] = React.useState<null | HTMLElement>(null);
  const [notifications, setNotifications] = React.useState<Notification[]>([]);
  const [darkMode, setDarkMode] = useState(false);
  const notifOpen = Boolean(notifAnchorEl);

  // Toggle dark/light mode
  const toggleDarkMode = () => {
    setDarkMode(prev => !prev);
  };

  console.log('[MainLayout] Rendering, location:', location.pathname);

  // Listen for WebSocket notifications from the server
  React.useEffect(() => {
    // Connect to notifications WebSocket channel
    notificationsWebSocket.connect('notifications');

    // Subscribe to server-sent notifications
    const unsubscribe = notificationsWebSocket.subscribe('app_notification', (data: any) => {
      console.log('Received server notification:', data);

      if (data && data.message) {
        const notification: Notification = {
          id: data.id || String(Date.now()),
          message: data.message,
          ts: data.timestamp || new Date().toISOString(),
          type: data.type || 'info',
          title: data.title,
          contractId: data.contractId,
          contractName: data.contractName,
          action: data.action
        };

        // Add notification sound for important updates
        if (notification.type === 'success' || notification.type === 'error') {
          try {
            const audioContext = new (window.AudioContext || (window as any).webkitAudioContext)();
            const oscillator = audioContext.createOscillator();
            const gainNode = audioContext.createGain();

            oscillator.connect(gainNode);
            gainNode.connect(audioContext.destination);

            oscillator.frequency.setValueAtTime(notification.type === 'success' ? 800 : 400, audioContext.currentTime);
            gainNode.gain.setValueAtTime(0.1, audioContext.currentTime);

            oscillator.start(audioContext.currentTime);
            oscillator.stop(audioContext.currentTime + 0.1);
          } catch (error) {
            // Audio context not supported, continue silently
          }
        }

        setNotifications(prev => {
          // Filter out info notifications - only show success, error, warning
          if (notification.type === 'info') {
            return prev;
          }

          // Check for duplicate notifications (same agent, contract, and status)
          const isDuplicate = prev.some(existing =>
            existing.contractId === notification.contractId &&
            existing.message === notification.message &&
            existing.type === notification.type
          );

          if (isDuplicate) {
            return prev; // Don't add duplicate notifications
          }

          // Remove any existing info notifications when adding other types
          const filtered = prev.filter(n => n.type !== 'info');

          return [notification, ...filtered].slice(0, 20);
        });
      }
    });

    return () => {
      unsubscribe?.();
      notificationsWebSocket.disconnect();
    };
  }, []);

  // Listen for global notifications from feature pages (local events)
  React.useEffect(() => {
    const handler = (e: any) => {
      const detail = e?.detail;
      if (!detail) return;

      // Handle different notification formats
      let notification: Notification;

      if (typeof detail === 'string') {
        // Simple string message - convert to success instead of info
        notification = {
          id: String(Date.now()),
          message: detail,
          ts: new Date().toISOString(),
          type: 'success'
        };
      } else if (detail.message) {
        // Enhanced notification object
        notification = {
          id: detail.id || String(Date.now()),
          message: detail.message,
          ts: new Date().toISOString(),
          type: detail.type || 'info',
          title: detail.title,
          contractId: detail.contractId,
          contractName: detail.contractName,
          action: detail.action
        };
      } else {
        return;
      }

      // Add notification sound for important updates
      if (notification.type === 'success' || notification.type === 'error') {
        try {
          // Create a simple notification sound
          const audioContext = new (window.AudioContext || (window as any).webkitAudioContext)();
          const oscillator = audioContext.createOscillator();
          const gainNode = audioContext.createGain();

          oscillator.connect(gainNode);
          gainNode.connect(audioContext.destination);

          oscillator.frequency.setValueAtTime(notification.type === 'success' ? 800 : 400, audioContext.currentTime);
          gainNode.gain.setValueAtTime(0.1, audioContext.currentTime);

          oscillator.start(audioContext.currentTime);
          oscillator.stop(audioContext.currentTime + 0.1);
        } catch (error) {
          // Audio context not supported, continue silently
        }
      }

      setNotifications(prev => {
        // Completely filter out info notifications - only show success, error, warning
        if (notification.type === 'info') {
          return prev; // Don't add any info notifications
        }

        // Remove any existing info notifications when adding other types
        const filtered = prev.filter(n => n.type !== 'info');

        return [notification, ...filtered].slice(0, 20);
      });
    };

    window.addEventListener('app:notify', handler as any);
    return () => window.removeEventListener('app:notify', handler as any);
  }, []);

  const isMobile = useMediaQuery('(max-width:900px)');
  const dispatch = useDispatch();

  const handleLogout = async () => {
    try {
      console.log('[MainLayout] Logging out user...');

      // Sign out from Firebase
      await signOut(auth);
      console.log('[MainLayout] Firebase sign out successful');

      // Update Redux state
      dispatch(setAuthenticated({ isAuthenticated: false, role: 'user' }));
      console.log('[MainLayout] Redux state updated');

      // Get App1 URL from environment variable or use default
      const app1Url = (process as any).env.REACT_APP_SIGNOUT_URL ||
        'https://gen-ai-poc-onboarding--app1.web.app' ||
        'https://gen-ai-poc-onboarding.web.app';

      console.log('[MainLayout] Redirecting to App1:', app1Url);

      // Redirect to App1 login page
      window.location.href = app1Url;
    } catch (error) {
      console.error('[MainLayout] Logout error:', error);
      // Still redirect even if signOut fails
      const app1Url = (process as any).env.REACT_APP_APP1_URL ||
        'https://gen-ai-poc-onboarding--app1.web.app' ||
        'https://gen-ai-poc-onboarding.web.app';
      window.location.href = app1Url;
    }
  };

  const handleNotificationClick = (notification: Notification) => {
    if (notification.action === 'view_contract' && notification.contractId) {
      // Navigate to contract details - works from any page
      navigate(`/contracts/${notification.contractId}`);
    } else if (notification.action === 'view_clause') {
      navigate('/clauses');
    } else if (notification.action === 'view_connector') {
      navigate('/connectors');
    }
    // Always close the notification menu
    setNotifAnchorEl(null);
  };

  const getNotificationIcon = (type: string) => {
    switch (type) {
      case 'success':
        return <CheckCircleIcon color="success" />;
      case 'error':
        return <ErrorIcon color="error" />;
      case 'warning':
        return <WarningIcon color="warning" />;
      default:
        return <InfoIcon color="info" />;
    }
  };

  const getNotificationColor = (type: string) => {
    switch (type) {
      case 'success':
        return '#4caf50';
      case 'error':
        return '#f44336';
      case 'warning':
        return '#ff9800';
      default:
        return '#2196f3';
    }
  };

  const formatTimestamp = (timestamp: string) => {
    const date = new Date(timestamp);
    const now = new Date();
    const diffMs = now.getTime() - date.getTime();
    const diffMins = Math.floor(diffMs / 60000);
    const diffHours = Math.floor(diffMs / 3600000);
    const diffDays = Math.floor(diffMs / 86400000);

    if (diffMins < 1) return 'Just now';
    if (diffMins < 60) return `${diffMins}m ago`;
    if (diffHours < 24) return `${diffHours}h ago`;
    if (diffDays < 7) return `${diffDays}d ago`;
    return date.toLocaleDateString();
  };

  const getUnreadCount = () => {
    return notifications.filter(n => {
      const diffMs = new Date().getTime() - new Date(n.ts).getTime();
      return diffMs < 300000; // 5 minutes
    }).length;
  };

  // Sidebar gradient colors based on dark/light mode - Galaxy theme
  const sidebarBg = darkMode
    ? 'linear-gradient(180deg, #0f0c29 0%, #302b63 50%, #24243e 100%)'
    : 'linear-gradient(180deg, #3d5a80 0%, #5c7caa 50%, #4a6fa5 100%)';

  const drawer = (
    <Box
      sx={{
        height: '100%',
        display: 'flex',
        flexDirection: 'column',
        background: sidebarBg,
        borderRight: 'none',
        width: sidebarMini ? SIDEBAR_MINI_WIDTH : SIDEBAR_WIDTH,
        transition: 'all 0.3s ease',
        boxShadow: '4px 0 20px rgba(0,0,0,0.15)',
      }}
    >
      {/* Logo Section */}
      <Box
        sx={{
          display: 'flex',
          alignItems: 'center',
          minHeight: 72,
          p: 2,
          justifyContent: sidebarMini ? 'center' : 'space-between',
          borderBottom: '1px solid rgba(255,255,255,0.15)',
        }}
      >
        <Link to="/contracts" style={{ display: 'flex', alignItems: 'center', textDecoration: 'none' }}>
          <KRELogo size={38} />
        </Link>
        {!isMobile && !sidebarMini && (
          <IconButton
            size="small"
            onClick={() => setSidebarMini(m => !m)}
            sx={{
              ml: 1,
              color: 'rgba(255,255,255,0.7)',
              '&:hover': { color: '#fff', bgcolor: 'rgba(255,255,255,0.1)' }
            }}
          >
            <ChevronLeftIcon />
          </IconButton>
        )}
        {!isMobile && sidebarMini && (
          <IconButton
            size="small"
            onClick={() => setSidebarMini(m => !m)}
            sx={{
              color: 'rgba(255,255,255,0.7)',
              '&:hover': { color: '#fff', bgcolor: 'rgba(255,255,255,0.1)' }
            }}
          >
            <ChevronRightIcon />
          </IconButton>
        )}
      </Box>

      {/* Navigation Items — Grouped Sections */}
      <List sx={{ flexGrow: 1, py: 1, overflowY: 'auto' }}>

        {/* ─── Section: Agentic AI ─── */}
        {!sidebarMini && (
          <ListItemButton
            onClick={() => setAgenticOpen(o => !o)}
            sx={{
              mx: 1.5,
              mb: 0.5,
              mt: 1,
              py: 0.8,
              borderRadius: '10px',
              borderLeft: '3px solid #a78bfa',
              background: 'rgba(167, 139, 250, 0.08)',
              '&:hover': { background: 'rgba(167, 139, 250, 0.15)' },
            }}
          >
            <ListItemIcon sx={{ minWidth: 32, color: '#a78bfa' }}>
              <SmartToyIcon sx={{ fontSize: 20 }} />
            </ListItemIcon>
            <ListItemText
              primary="Agentic AI"
              primaryTypographyProps={{
                fontSize: '0.7rem',
                fontWeight: 700,
                textTransform: 'uppercase',
                letterSpacing: '0.1em',
                color: 'rgba(255,255,255,0.9)',
              }}
            />
            {agenticOpen ? (
              <ExpandLessIcon sx={{ color: 'rgba(255,255,255,0.5)', fontSize: 18 }} />
            ) : (
              <ExpandMoreIcon sx={{ color: 'rgba(255,255,255,0.5)', fontSize: 18 }} />
            )}
          </ListItemButton>
        )}

        <Collapse in={sidebarMini || agenticOpen} timeout="auto" unmountOnExit>
          {agenticAIItems.map((item) => (
            <Tooltip
              key={item.label}
              title={sidebarMini ? item.label : ''}
              placement="right"
              arrow
            >
              <ListItemButton
                component={Link}
                to={item.path}
                selected={location.pathname.startsWith(item.path)}
                onClick={() => setMobileOpen(false)}
                sx={{
                  borderRadius: '12px',
                  mx: 1.5,
                  my: 0.4,
                  py: 1,
                  position: 'relative',
                  color: location.pathname.startsWith(item.path) ? '#fff' : 'rgba(255,255,255,0.7)',
                  background: location.pathname.startsWith(item.path)
                    ? 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)'
                    : 'transparent',
                  boxShadow: location.pathname.startsWith(item.path)
                    ? '0 4px 15px rgba(102, 126, 234, 0.4)'
                    : 'none',
                  '&:hover': {
                    background: location.pathname.startsWith(item.path)
                      ? 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)'
                      : 'rgba(255,255,255,0.08)',
                    color: '#fff',
                  },
                  justifyContent: sidebarMini ? 'center' : 'flex-start',
                  px: sidebarMini ? 1.5 : 2,
                  transition: 'all 0.25s ease',
                }}
              >
                <ListItemIcon
                  sx={{
                    minWidth: sidebarMini ? 0 : 36,
                    justifyContent: 'center',
                    color: 'inherit',
                  }}
                >
                  {item.icon}
                </ListItemIcon>
                {!sidebarMini && (
                  <ListItemText
                    primary={item.label}
                    primaryTypographyProps={{
                      fontSize: '0.84rem',
                      fontWeight: location.pathname.startsWith(item.path) ? 600 : 500,
                      letterSpacing: '0.02em',
                    }}
                  />
                )}
              </ListItemButton>
            </Tooltip>
          ))}
        </Collapse>

        {/* ─── Divider ─── */}
        <Divider sx={{ my: 1.5, mx: 2, borderColor: 'rgba(255,255,255,0.1)' }} />

        {/* ─── Section: Contract Management ─── */}
        {!sidebarMini && (
          <ListItemButton
            onClick={() => setContractOpen(o => !o)}
            sx={{
              mx: 1.5,
              mb: 0.5,
              py: 0.8,
              borderRadius: '10px',
              borderLeft: '3px solid #38bdf8',
              background: 'rgba(56, 189, 248, 0.08)',
              '&:hover': { background: 'rgba(56, 189, 248, 0.15)' },
            }}
          >
            <ListItemIcon sx={{ minWidth: 32, color: '#38bdf8' }}>
              <DescriptionIcon sx={{ fontSize: 20 }} />
            </ListItemIcon>
            <ListItemText
              primary="Contract Management"
              primaryTypographyProps={{
                fontSize: '0.7rem',
                fontWeight: 700,
                textTransform: 'uppercase',
                letterSpacing: '0.1em',
                color: 'rgba(255,255,255,0.9)',
              }}
            />
            {contractOpen ? (
              <ExpandLessIcon sx={{ color: 'rgba(255,255,255,0.5)', fontSize: 18 }} />
            ) : (
              <ExpandMoreIcon sx={{ color: 'rgba(255,255,255,0.5)', fontSize: 18 }} />
            )}
          </ListItemButton>
        )}

        <Collapse in={sidebarMini || contractOpen} timeout="auto" unmountOnExit>
          {contractMgmtItems.map((item) => (
            <Tooltip
              key={item.label}
              title={sidebarMini ? item.label : ''}
              placement="right"
              arrow
            >
              <ListItemButton
                component={Link}
                to={item.path}
                selected={location.pathname.startsWith(item.path)}
                onClick={() => setMobileOpen(false)}
                sx={{
                  borderRadius: '12px',
                  mx: 1.5,
                  my: 0.4,
                  py: 1,
                  position: 'relative',
                  color: location.pathname.startsWith(item.path) ? '#fff' : 'rgba(255,255,255,0.7)',
                  background: location.pathname.startsWith(item.path)
                    ? 'linear-gradient(135deg, #38bdf8 0%, #0ea5e9 100%)'
                    : 'transparent',
                  boxShadow: location.pathname.startsWith(item.path)
                    ? '0 4px 15px rgba(56, 189, 248, 0.35)'
                    : 'none',
                  '&:hover': {
                    background: location.pathname.startsWith(item.path)
                      ? 'linear-gradient(135deg, #38bdf8 0%, #0ea5e9 100%)'
                      : 'rgba(255,255,255,0.08)',
                    color: '#fff',
                  },
                  justifyContent: sidebarMini ? 'center' : 'flex-start',
                  px: sidebarMini ? 1.5 : 2,
                  transition: 'all 0.25s ease',
                }}
              >
                <ListItemIcon
                  sx={{
                    minWidth: sidebarMini ? 0 : 36,
                    justifyContent: 'center',
                    color: 'inherit',
                  }}
                >
                  {item.icon}
                </ListItemIcon>
                {!sidebarMini && (
                  <ListItemText
                    primary={item.label}
                    primaryTypographyProps={{
                      fontSize: '0.84rem',
                      fontWeight: location.pathname.startsWith(item.path) ? 600 : 500,
                      letterSpacing: '0.02em',
                    }}
                  />
                )}
              </ListItemButton>
            </Tooltip>
          ))}
        </Collapse>

        {/* ─── Chat Action ─── */}
        <Divider sx={{ my: 1.5, mx: 2, borderColor: 'rgba(255,255,255,0.1)' }} />
        <Tooltip title={sidebarMini ? 'Chat' : ''} placement="right" arrow>
          <ListItemButton
            onClick={() => setChatOpen(true)}
            sx={{
              borderRadius: '12px',
              mx: 1.5,
              py: 1,
              color: 'rgba(255,255,255,0.7)',
              '&:hover': {
                background: 'rgba(255,255,255,0.08)',
                color: '#fff',
              },
              justifyContent: sidebarMini ? 'center' : 'flex-start',
              px: sidebarMini ? 1.5 : 2,
            }}
          >
            <ListItemIcon sx={{ minWidth: sidebarMini ? 0 : 36, justifyContent: 'center', color: 'inherit' }}>
              <ChatBubbleOutlineIcon />
            </ListItemIcon>
            {!sidebarMini && <ListItemText primary="Chat" primaryTypographyProps={{ fontSize: '0.84rem', fontWeight: 500 }} />}
          </ListItemButton>
        </Tooltip>
      </List>

      {/* Footer branding */}
      {!sidebarMini && (
        <Box sx={{ p: 2, borderTop: '1px solid rgba(255,255,255,0.1)' }}>
          <Typography
            variant="caption"
            sx={{
              color: 'rgba(255,255,255,0.4)',
              display: 'block',
              textAlign: 'center',
              fontSize: '0.7rem',
            }}
          >
            Powered by KRE AI
          </Typography>
        </Box>
      )}
    </Box>
  );

  return (
    <DarkModeContext.Provider value={{ darkMode, toggleDarkMode }}>
      <div className={styles.root}>
        <AppBar
          position="fixed"
          color="default"
          elevation={0}
          sx={{
            background: darkMode
              ? 'linear-gradient(135deg, #0f0c29 0%, #302b63 50%, #24243e 100%)'
              : 'linear-gradient(135deg, #3d5a80 0%, #5c7caa 100%)',
            color: '#fff',
            boxShadow: darkMode
              ? '0 4px 20px rgba(48, 43, 99, 0.5)'
              : '0 4px 20px rgba(61, 90, 128, 0.3)',
            minHeight: 72,
            height: 72,
            justifyContent: 'center',
            zIndex: 1201,
          }}
        >
          <Toolbar sx={{ minHeight: 72, height: 72, display: 'flex', justifyContent: 'space-between' }}>
            {isMobile && (
              <IconButton edge="start" sx={{ color: '#fff' }} aria-label="menu" onClick={() => setMobileOpen(true)}>
                <MenuIcon />
              </IconButton>
            )}
            {/* Left side - Logo */}
            <Box sx={{ display: 'flex', alignItems: 'center' }}>
              <KRELogo size={38} />
            </Box>

            {/* Center - Title and Tagline */}
            <Box sx={{
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              position: 'absolute',
              left: '50%',
              transform: 'translateX(-50%)',
            }}>
              <Typography
                variant="h5"
                sx={{
                  fontWeight: 700,
                  color: '#fff',
                  letterSpacing: '-0.5px',
                  lineHeight: 1.2,
                  textShadow: '0 2px 4px rgba(0,0,0,0.1)',
                  fontSize: { xs: '1rem', sm: '1.25rem', md: '1.5rem' },
                }}
              >
                Agentic AI Platform
              </Typography>
              <Typography
                variant="caption"
                sx={{
                  color: 'rgba(255,255,255,0.85)',
                  fontWeight: 500,
                  letterSpacing: '0.5px',
                  fontSize: { xs: '0.6rem', sm: '0.7rem', md: '0.75rem' },
                }}
              >
                Next-Gen AI Contract Automation
              </Typography>
            </Box>
            <Box sx={{ display: 'flex', alignItems: 'center' }}>
              <Tooltip
                title={
                  <Box>
                    <Typography variant="body2" sx={{ fontWeight: 600, mb: 0.5 }}>
                      {getUnreadCount() > 0 ? `${getUnreadCount()} unread notifications` : 'No new notifications'}
                    </Typography>
                    {notifications.length > 0 && (
                      <Typography variant="caption" color="text.secondary">
                        Click to view all notifications
                      </Typography>
                    )}
                  </Box>
                }
                arrow
                placement="bottom"
              >
                <IconButton
                  aria-label="Notifications"
                  onClick={(e) => setNotifAnchorEl(e.currentTarget)}
                  sx={{
                    color: '#fff',
                    background: 'rgba(255, 255, 255, 0.15)',
                    backdropFilter: 'blur(10px)',
                    '&:hover': {
                      background: 'rgba(255, 255, 255, 0.25)',
                      transform: 'scale(1.05)'
                    },
                    mr: 1,
                    transition: 'all 0.2s ease'
                  }}
                >
                  <Badge
                    badgeContent={getUnreadCount() || undefined}
                    color="error"
                    max={99}
                    invisible={getUnreadCount() === 0}
                  >
                    <NotificationsNoneIcon sx={{ fontSize: 24, color: '#fff' }} />
                  </Badge>
                </IconButton>
              </Tooltip>
              {/* Dark/Light Mode Toggle */}
              <Tooltip title={darkMode ? 'Switch to Light Mode' : 'Switch to Dark Mode'}>
                <IconButton
                  onClick={toggleDarkMode}
                  aria-label="Toggle dark mode"
                  sx={{
                    color: '#fff',
                    background: 'rgba(255, 255, 255, 0.15)',
                    backdropFilter: 'blur(10px)',
                    '&:hover': { background: 'rgba(255, 255, 255, 0.25)' },
                    ml: 1,
                    transition: 'all 0.2s ease',
                  }}
                >
                  {darkMode ? <LightModeIcon sx={{ fontSize: 22 }} /> : <DarkModeIcon sx={{ fontSize: 22 }} />}
                </IconButton>
              </Tooltip>
              <IconButton
                onClick={handleLogout}
                aria-label="Logout"
                sx={{
                  color: '#fff',
                  background: 'rgba(255, 255, 255, 0.15)',
                  backdropFilter: 'blur(10px)',
                  '&:hover': { background: 'rgba(255, 255, 255, 0.25)' },
                  ml: 1,
                  transition: 'all 0.2s ease',
                }}
              >
                <ExitToAppIcon sx={{ fontSize: 24 }} />
              </IconButton>
            </Box>
          </Toolbar>
        </AppBar>
        <Menu
          anchorEl={notifAnchorEl}
          open={notifOpen}
          onClose={() => setNotifAnchorEl(null)}
          transformOrigin={{ vertical: 'top', horizontal: 'right' }}
          anchorOrigin={{ vertical: 'bottom', horizontal: 'right' }}
          PaperProps={{
            sx: {
              width: 400,
              maxHeight: 500,
              overflow: 'auto',
              boxShadow: '0 8px 32px rgba(0,0,0,0.12)',
              border: '1px solid #e0e0e0',
              borderRadius: 2
            }
          }}
        >
          <Box sx={{ p: 2, borderBottom: '1px solid #e0e0e0', bgcolor: '#fafafa', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <Typography variant="h6" sx={{ fontWeight: 600 }}>
              Notifications ({getUnreadCount()} unread)
            </Typography>
            {notifications.length > 0 && (
              <Tooltip title="Clear All Notifications">
                <IconButton
                  size="small"
                  onClick={() => setNotifications([])}
                  sx={{ color: 'text.secondary' }}
                >
                  <Typography variant="caption" sx={{ fontSize: '0.7rem' }}>
                    Clear All
                  </Typography>
                </IconButton>
              </Tooltip>
            )}
          </Box>

          {notifications.length === 0 ? (
            <MenuItem disabled sx={{ py: 3 }}>
              <Box sx={{ textAlign: 'center', width: '100%' }}>
                <NotificationsNoneIcon sx={{ fontSize: 48, color: 'text.secondary', mb: 1 }} />
                <Typography variant="body2" color="text.secondary">No notifications yet</Typography>
              </Box>
            </MenuItem>
          ) : (
            <>
              {notifications.slice(0, 15).map(n => (
                <MenuItem
                  key={n.id}
                  onClick={() => handleNotificationClick(n)}
                  sx={{
                    py: 1.5,
                    px: 2,
                    borderBottom: '1px solid #f0f0f0',
                    '&:hover': { bgcolor: '#f5f5f5' },
                    cursor: n.action ? 'pointer' : 'default'
                  }}
                >
                  <Box sx={{ display: 'flex', alignItems: 'flex-start', width: '100%' }}>
                    <Avatar
                      sx={{
                        bgcolor: getNotificationColor(n.type),
                        width: 32,
                        height: 32,
                        mr: 2,
                        mt: 0.5
                      }}
                    >
                      {getNotificationIcon(n.type)}
                    </Avatar>

                    <Box sx={{ flex: 1, minWidth: 0 }}>
                      <Box sx={{ display: 'flex', alignItems: 'center', mb: 0.5 }}>
                        {n.title && (
                          <Typography variant="subtitle2" sx={{ fontWeight: 600, mr: 1, color: getNotificationColor(n.type) }}>
                            {n.title}
                          </Typography>
                        )}
                        <Chip
                          label={n.type}
                          size="small"
                          sx={{
                            bgcolor: getNotificationColor(n.type),
                            color: 'white',
                            fontSize: '0.7rem',
                            height: 20
                          }}
                        />
                      </Box>

                      <Typography variant="body2" sx={{ mb: 0.5, lineHeight: 1.4 }}>
                        {n.message}
                      </Typography>

                      <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                        <Typography variant="caption" color="text.secondary">
                          {formatTimestamp(n.ts)}
                        </Typography>

                        {n.contractId && (
                          <Tooltip title="View Contract Details">
                            <Chip
                              label="View Contract"
                              size="small"
                              color="primary"
                              variant="outlined"
                              onClick={(e) => { e.stopPropagation(); handleNotificationClick(n); }}
                              sx={{ cursor: 'pointer', fontSize: '0.7rem' }}
                            />
                          </Tooltip>
                        )}
                      </Box>
                    </Box>
                  </Box>
                </MenuItem>
              ))}

              {notifications.length > 15 && (
                <MenuItem disabled sx={{ py: 2, textAlign: 'center' }}>
                  <Typography variant="body2" color="text.secondary">
                    Showing 15 of {notifications.length} notifications
                  </Typography>
                </MenuItem>
              )}
            </>
          )}
        </Menu>
        {isMobile ? (
          <>
            <Drawer
              variant="temporary"
              open={mobileOpen}
              onClose={() => setMobileOpen(false)}
              ModalProps={{ keepMounted: true }}
              classes={{ paper: styles.drawerPaper }}
              sx={{ display: { xs: 'block', sm: 'none' }, zIndex: 1200 }}
            >
              {drawer}
            </Drawer>
            <main className={styles.main} style={{ marginTop: 72 }}>
              <Outlet />
              <ChatModal open={chatOpen} onClose={() => setChatOpen(false)} apiEndpoint="/chat/global" title="AI Knowledge Assistant" subtitle="Ask questions about contracts, clauses, and more." />
            </main>
          </>
        ) : (
          <>
            <Drawer
              variant="permanent"
              className={styles.drawer}
              classes={{ paper: styles.drawerPaper }}
              open
              sx={{
                width: sidebarMini ? SIDEBAR_MINI_WIDTH : SIDEBAR_WIDTH,
                flexShrink: 0,
                transition: 'width 0.2s',
                [`& .MuiDrawer-paper`]: {
                  width: sidebarMini ? SIDEBAR_MINI_WIDTH : SIDEBAR_WIDTH,
                  boxSizing: 'border-box',
                  borderRight: '1px solid #f0f0f0',
                  background: '#fff',
                  transition: 'width 0.2s',
                  overflowX: 'hidden',
                },
              }}
            >
              {drawer}
            </Drawer>
            <Box
              sx={{
                flexGrow: 1,
                background: darkMode ? galaxyBackgroundDark : galaxyBackgroundLight,
                minHeight: '100vh',
                position: 'relative',
                '&::before': darkMode ? {
                  content: '""',
                  position: 'absolute',
                  top: 0,
                  left: 0,
                  right: 0,
                  bottom: 0,
                  background: 'url("data:image/svg+xml,%3Csvg viewBox=\'0 0 400 400\' xmlns=\'http://www.w3.org/2000/svg\'%3E%3Cfilter id=\'noiseFilter\'%3E%3CfeTurbulence type=\'fractalNoise\' baseFrequency=\'0.9\' numOctaves=\'3\' stitchTiles=\'stitch\'/%3E%3C/filter%3E%3Crect width=\'100%25\' height=\'100%25\' filter=\'url(%23noiseFilter)\'/%3E%3C/svg%3E")',
                  opacity: 0.03,
                  pointerEvents: 'none',
                } : {},
              }}
            >
              <main className={styles.main} style={{ marginTop: 72, position: 'relative', zIndex: 1 }}>
                <Outlet />
                <ChatModal open={chatOpen} onClose={() => setChatOpen(false)} apiEndpoint="/chat/global" title="AI Knowledge Assistant" subtitle="Ask questions about contracts, clauses, and more." />
              </main>
            </Box>
          </>
        )}
      </div>
    </DarkModeContext.Provider>
  );
} 