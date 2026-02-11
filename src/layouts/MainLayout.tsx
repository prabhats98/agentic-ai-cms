import React, { useState } from 'react';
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
  Tooltip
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

const navItems: Array<
  | { label: string; icon: React.ReactNode; path: string; type: 'nav' }
  | { label: string; icon: React.ReactNode; type: 'action' }
> = [
  { label: 'Contracts', icon: <DescriptionIcon />, path: '/contracts', type: 'nav' },
  { label: 'Contract Creation', icon: <ChatBubbleOutlineIcon />, path: '/contract-creation', type: 'nav' },
  { label: 'Pipeline Builder', icon: <AccountTreeIcon />, path: '/pipeline-builder', type: 'nav' },
  { label: 'Agentic Pipelines', icon: <AccountTreeIcon />, path: '/agentic-pipelines', type: 'nav' },
  { label: 'Agent Creation', icon: <SmartToyIcon />, path: '/agents', type: 'nav' },
  { label: 'Agents List', icon: <ViewListIcon />, path: '/agents-list', type: 'nav' },
  { label: 'Validation Rules', icon: <GavelIcon />, path: '/validation-rules', type: 'nav' },
  { label: 'Clauses', icon: <LibraryBooksIcon />, path: '/clauses', type: 'nav' },
  { label: 'Taxonomies', icon: <CategoryIcon />, path: '/taxonomies', type: 'nav' },
  { label: 'Connectors', icon: <LinkIcon />, path: '/connectors', type: 'nav' },
  { label: 'Chat', icon: <ChatBubbleOutlineIcon />, type: 'action' },
];

// Agent symbol component
const AgentSymbol = ({ size = 40, color = '#2B3A8B' }: { size?: number; color?: string }) => (
  <SmartToyIcon sx={{ fontSize: size, color, filter: 'drop-shadow(0 2px 6px rgba(43,58,139,0.10))' }} />
);
const SIDEBAR_WIDTH = 220;
const SIDEBAR_MINI_WIDTH = 64;

export default function MainLayout() {
  const location = useLocation();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = React.useState(false);
  const [sidebarMini, setSidebarMini] = useState(false);
  const [chatOpen, setChatOpen] = React.useState(false);
  const [notifAnchorEl, setNotifAnchorEl] = React.useState<null | HTMLElement>(null);
  const [notifications, setNotifications] = React.useState<Notification[]>([]);
  const notifOpen = Boolean(notifAnchorEl);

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

  const drawer = (
    <Box sx={{ height: '100%', display: 'flex', flexDirection: 'column', bgcolor: '#fff', borderRight: '1px solid #f0f0f0', width: sidebarMini ? SIDEBAR_MINI_WIDTH : SIDEBAR_WIDTH, transition: 'width 0.2s' }}>
      <Box sx={{ display: 'flex', alignItems: 'center', minHeight: 80, p: 2, justifyContent: sidebarMini ? 'center' : 'space-between' }}>
        <Link to="/contracts" style={{ display: 'flex', alignItems: 'center', textDecoration: 'none' }}>
          <AgentSymbol size={40} />
        </Link>
        {!isMobile && (
          <IconButton size="small" onClick={() => setSidebarMini(m => !m)} sx={{ ml: sidebarMini ? 0 : 1 }}>
            {sidebarMini ? <ChevronRightIcon /> : <ChevronLeftIcon />}
          </IconButton>
        )}
      </Box>
      <List sx={{ flexGrow: 1 }}>
        {navItems.map((item, idx) => (
          item.type === 'nav' && 'path' in item ? (
            <ListItemButton
              key={item.label}
              component={Link}
              to={item.path}
              selected={location.pathname.startsWith(item.path)}
              onClick={() => setMobileOpen(false)}
              sx={{
                borderRadius: 2,
                mx: 1,
                my: 0.5,
                position: 'relative',
                backgroundColor: location.pathname.startsWith(item.path) ? 'rgba(43, 58, 139, 0.08)' : 'inherit',
                fontWeight: location.pathname.startsWith(item.path) ? 600 : 400,
                '&:hover': {
                  backgroundColor: 'rgba(43, 58, 139, 0.12)',
                },
                '&::before': location.pathname.startsWith(item.path)
                  ? {
                      content: '""',
                      position: 'absolute',
                      left: 0,
                      top: 8,
                      bottom: 8,
                      width: 4,
                      borderRadius: 2,
                      background: '#2B3A8B',
                    }
                  : {},
                justifyContent: sidebarMini ? 'center' : 'flex-start',
                px: sidebarMini ? 1 : 2,
                transition: 'all 0.2s',
              }}
            >
              <ListItemIcon sx={{ minWidth: 36, justifyContent: 'center' }}>{item.icon}</ListItemIcon>
              {!sidebarMini && <ListItemText primary={item.label} />}
            </ListItemButton>
          ) : item.type === 'action' ? (
            <React.Fragment key={item.label}>
              <Divider sx={{ my: 1, mx: 2 }} />
              <ListItemButton
                onClick={() => setChatOpen(true)}
                sx={{ borderRadius: 2 }}
              >
                <ListItemIcon sx={{ minWidth: 36, justifyContent: 'center' }}>{item.icon}</ListItemIcon>
                {!sidebarMini && <ListItemText primary={item.label} />}
              </ListItemButton>
            </React.Fragment>
          ) : null
        ))}
      </List>
    </Box>
  );

  return (
    <div className={styles.root}>
      <AppBar
        position="fixed"
        color="default"
        elevation={1}
        sx={{
          background: '#fff',
          color: '#222',
          boxShadow: '0 2px 8px 0 rgba(43,58,139,0.04)',
          borderBottom: '1px solid #f0f0f0',
          minHeight: 64,
          height: 64,
          justifyContent: 'center',
          zIndex: 1201,
        }}
      >
        <Toolbar sx={{ minHeight: 64, height: 64, display: 'flex', justifyContent: 'space-between' }}>
          {isMobile && (
            <IconButton edge="start" color="inherit" aria-label="menu" onClick={() => setMobileOpen(true)}>
              <MenuIcon />
            </IconButton>
          )}
          <Box sx={{ display: 'flex', alignItems: 'center' }}>
            <AgentSymbol size={48} />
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
                color="primary"
                aria-label="Notifications"
                onClick={(e) => setNotifAnchorEl(e.currentTarget)}
                sx={{ 
                  background: 'rgba(43, 58, 139, 0.08)', 
                  '&:hover': { 
                    background: 'rgba(43, 58, 139, 0.16)',
                    transform: 'scale(1.05)'
                  }, 
                  mr: 1,
                  transition: 'all 0.2s ease'
                }}
              >
                              <Badge 
                badgeContent={getUnreadCount() || undefined} 
                color="error" 
                variant={getUnreadCount() > 0 ? 'standard' : 'standard'}
                max={99}
                invisible={getUnreadCount() === 0}
              >
                <NotificationsNoneIcon sx={{ fontSize: 26 }} />
              </Badge>
              </IconButton>
            </Tooltip>
          <IconButton
            color="primary"
            onClick={handleLogout}
            aria-label="Logout"
            sx={{
              background: 'rgba(43, 58, 139, 0.08)',
              '&:hover': { background: 'rgba(43, 58, 139, 0.16)' },
              ml: 1,
              transition: 'background 0.2s',
            }}
          >
            <ExitToAppIcon sx={{ fontSize: 30 }} />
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
          <main className={styles.main} style={{ marginTop: 32 }}>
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
          <Box sx={{ flexGrow: 1 }}>
            <main className={styles.main} style={{ marginTop: 32 }}>
              <Outlet />
              <ChatModal open={chatOpen} onClose={() => setChatOpen(false)} apiEndpoint="/chat/global" title="AI Knowledge Assistant" subtitle="Ask questions about contracts, clauses, and more." />
            </main>
          </Box>
        </>
      )}
    </div>
  );
} 