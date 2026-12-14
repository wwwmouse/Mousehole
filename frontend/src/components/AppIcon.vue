<script setup lang="ts">
import { computed, type Component } from 'vue'
import {
  Activity,
  AlertTriangle,
  Archive,
  ArrowLeft,
  ArrowUpRight,
  BarChart3,
  BookOpen,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Clock,
  Command,
  Copy,
  Cpu,
  Database,
  Download,
  ExternalLink,
  FileCode2,
  FileSpreadsheet,
  FileText,
  Filter,
  Flag,
  Folder,
  Home,
  Info,
  Layers,
  LayoutGrid,
  Library,
  List,
  Maximize2,
  Minimize2,
  Moon,
  MoreHorizontal,
  PanelLeft,
  PanelRight,
  Pencil,
  Pin,
  Play,
  Plus,
  RefreshCw,
  Search,
  SendHorizontal,
  Settings,
  SlidersHorizontal,
  Sparkles,
  Sun,
  Trash2,
  Upload,
  Wand2,
  X,
  Zap,
} from 'lucide-vue-next'

const props = withDefaults(
  defineProps<{
    name: string
    size?: number
    strokeWidth?: number
  }>(),
  { size: 17, strokeWidth: 1.75 },
)

const ICON_MAP: Record<string, Component> = {
  home: Home,
  folder: Folder,
  library: Library,
  settings: Settings,
  panel: PanelLeft,
  'panel-right': PanelRight,
  plus: Plus,
  search: Search,
  upload: Upload,
  trash: Trash2,
  close: X,
  'chevron-right': ChevronRight,
  'chevron-left': ChevronLeft,
  'chevron-down': ChevronDown,
  'arrow-left': ArrowLeft,
  'arrow-up-right': ArrowUpRight,
  file: FileText,
  'file-code': FileCode2,
  'file-sheet': FileSpreadsheet,
  check: Check,
  flag: Flag,
  filter: Filter,
  pin: Pin,
  alert: AlertTriangle,
  info: Info,
  archive: Archive,
  refresh: RefreshCw,
  edit: Pencil,
  clock: Clock,
  sparkles: Sparkles,
  send: SendHorizontal,
  external: ExternalLink,
  chart: BarChart3,
  database: Database,
  more: MoreHorizontal,
  layers: Layers,
  activity: Activity,
  download: Download,
  play: Play,
  sun: Sun,
  moon: Moon,
  grid: LayoutGrid,
  list: List,
  maximize: Maximize2,
  minimize: Minimize2,
  'book-open': BookOpen,
  command: Command,
  copy: Copy,
  cpu: Cpu,
  sliders: SlidersHorizontal,
  wand: Wand2,
  zap: Zap,
}

const iconComponent = computed(() => ICON_MAP[props.name] ?? FileText)
</script>

<template>
  <component
    :is="iconComponent"
    :size="size"
    :stroke-width="strokeWidth"
    aria-hidden="true"
    focusable="false"
  />
</template>
