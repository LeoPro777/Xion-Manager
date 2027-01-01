import React, { useState, useEffect, useRef } from 'react';
import { 
  Package, 
  ArrowRightLeft, 
  Search, 
  AlertTriangle, 
  Truck, 
  Plus, 
  Edit, 
  Trash2, 
  LayoutGrid, 
  List, 
  FileSpreadsheet, 
  TrendingDown, 
  Layers, 
  DollarSign, 
  X, 
  Boxes, 
  Store, 
  Filter,
  SlidersHorizontal,
  FolderTree,
  Upload,
  Download,
  Check,
  RefreshCw,
  History,
  Eye,
  EyeOff
} from 'lucide-react';
import * as XLSX from 'xlsx';
import { api, resolveImageUrl } from '../services/api';
import { ProductInventory, Branch, ComboItem, CategoryItem, StockAdjustmentDTO, InventoryTransaction } from '../types';
import { useCurrency } from '../utils/currency';
import { PaginationBar } from '../components/PaginationBar';

export const InventoryPage: React.FC = () => {
  const { baseCurrency, enabledCurrencies, baseMeta, formatBase, formatSecondaries, convertTo } = useCurrency();
  const [items, setItems] = useState<ProductInventory[]>([]);
  const [branches, setBranches] = useState<Branch[]>([]);
  const [categories, setCategories] = useState<CategoryItem[]>([]);
  const [selectedBranch, setSelectedBranch] = useState<string>('all');
  const [exchangeRate, setExchangeRate] = useState<number>(37.50);
  
  // Views & Filters
  const [viewMode, setViewMode] = useState<'list' | 'cards'>('list');
  const [searchTerm, setSearchTerm] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('ALL');
  const [stockStatusFilter, setStockStatusFilter] = useState<'ALL' | 'OPTIMAL' | 'LOW' | 'OUT'>('ALL');
  const [page, setPage] = useState<number>(1);
  const [pageSize, setPageSize] = useState<number>(25);

  // Modals
  const [showProductModal, setShowProductModal] = useState(false);
  const [editingProduct, setEditingProduct] = useState<ProductInventory | null>(null);

  // Shrinkage Modal
  const [showShrinkageModal, setShowShrinkageModal] = useState(false);
  const [shrinkageProduct, setShrinkageProduct] = useState<ProductInventory | null>(null);
  const [shrinkageQty, setShrinkageQty] = useState('');
  const [shrinkageReason, setShrinkageReason] = useState<'Dañado/Vencido' | 'Pérdida/Robo' | 'Consumo Interno' | 'Ajuste de Conteo'>('Dañado/Vencido');
  const [shrinkageNote, setShrinkageNote] = useState('');
  
  // Transfer Modal
  const [showTransferModal, setShowTransferModal] = useState(false);
  const [transferOrigin, setTransferOrigin] = useState('branch-1');
  const [transferDestination, setTransferDestination] = useState('branch-2');
  const [transferProduct, setTransferProduct] = useState('');
  const [transferQty, setTransferQty] = useState('10');
  const [transferNote, setTransferNote] = useState('');

  // Stock Adjustment Modal
  const [showAdjustModal, setShowAdjustModal] = useState(false);
  const [adjustingProduct, setAdjustingProduct] = useState<ProductInventory | null>(null);
  const [adjustMode, setAdjustMode] = useState<'NEW_QUANTITY' | 'DELTA'>('NEW_QUANTITY');
  const [adjustValue, setAdjustValue] = useState('');
  const [adjustReason, setAdjustReason] = useState<string>('Inventario Físico / Conteo');
  const [adjustNotes, setAdjustNotes] = useState('');

  // Category Creation Modal
  const [showCategoryModal, setShowCategoryModal] = useState(false);
  const [newCatName, setNewCatName] = useState('');
  const [newCatParentId, setNewCatParentId] = useState('');
  const [newCatDesc, setNewCatDesc] = useState('');

  // Excel Modal State
  const [showExcelModal, setShowExcelModal] = useState(false);
  const [importPreview, setImportPreview] = useState<any[]>([]);
  const [importError, setImportError] = useState<string>('');
  const [importSuccessMsg, setImportSuccessMsg] = useState<string>('');
  const [isImporting, setIsImporting] = useState<boolean>(false);

  // Movimientos Modal State
  const [showMovimientosModal, setShowMovimientosModal] = useState(false);
  const [kardexProduct, setMovimientosProduct] = useState<ProductInventory | null>(null);
  const [kardexTransactions, setMovimientosTransactions] = useState<InventoryTransaction[]>([]);
  const [loadingMovimientos, setLoadingMovimientos] = useState(false);
  const [kardexFilterType, setMovimientosFilterType] = useState<'ALL' | 'IN' | 'OUT'>('ALL');

  const handleOpenMovimientos = async (product?: ProductInventory) => {
    setMovimientosProduct(product || null);
    setShowMovimientosModal(true);
    setLoadingMovimientos(true);
    try {
      const txs = await api.getInventoryTransactions(product?.id || product?.product_id);
      setMovimientosTransactions(txs);
    } catch {
      setMovimientosTransactions([]);
    } finally {
      setLoadingMovimientos(false);
    }
  };

  // Form State for Product Add / Edit
  const [formSku, setFormSku] = useState('');
  const [formBarcode, setFormBarcode] = useState('');
  const [formName, setFormName] = useState('');
  const [formDescription, setFormDescription] = useState('');
  const [formCategory, setFormCategory] = useState('Víveres');
  const [formCostPrice, setFormCostPrice] = useState('0');
  const [formSalePrice, setFormSalePrice] = useState('0');
  const [formWholesalePrice, setFormWholesalePrice] = useState('0');
  const [formPackageQty, setFormPackageQty] = useState('1');
  const [formProductType, setFormProductType] = useState<'physical' | 'service' | 'virtual'>('physical');
  const [formTaxType, setFormTaxType] = useState<'none' | 'vat' | 'islr'>('none');
  const [formUnitMeasure, setFormUnitMeasure] = useState('UND');
  const [formCurrentStock, setFormCurrentStock] = useState('0');
  const [formMinStockAlert, setFormMinStockAlert] = useState('5');
  const [formImageUrl, setFormImageUrl] = useState('');
  const [formComboItems, setFormComboItems] = useState<ComboItem[]>([]);
  const [isUploadingProductImage, setIsUploadingProductImage] = useState(false);
  const productImageInputRef = useRef<HTMLInputElement>(null);

  const handleProductImageFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setIsUploadingProductImage(true);
    try {
      const res = await api.uploadProductImage(file, formImageUrl);
      if (res.image_url) {
        setFormImageUrl(res.image_url);
      }
    } catch (err: any) {
      console.error('Error al subir imagen de producto:', err);
      alert(err?.message || 'Error al subir la imagen. Verifica tu conexión e intenta de nuevo.');
    } finally {
      setIsUploadingProductImage(false);
      // Reset input so same file can be retried
      if (productImageInputRef.current) productImageInputRef.current.value = '';
    }
  };

  useEffect(() => {
    loadData();
    const savedView = localStorage.getItem('xion_inventory_view');
    if (savedView === 'list' || savedView === 'cards') {
      setViewMode(savedView);
    }

    const handleSettingsUpdated = (e: Event) => {
      const customEvent = e as CustomEvent;
      if (customEvent.detail?.current_exchange_rate_bs) {
        setExchangeRate(Number(customEvent.detail.current_exchange_rate_bs));
      }
    };
    window.addEventListener('xion:settings-updated', handleSettingsUpdated);
    return () => window.removeEventListener('xion:settings-updated', handleSettingsUpdated);
  }, []);

  const loadData = async () => {
    const [inv, brs, rateCfg, cats] = await Promise.all([
      api.getInventory(),
      api.getBranches(),
      api.getExchangeRate(),
      api.getCategories()
    ]);
    setItems(inv);
    setBranches(brs);
    setCategories(cats);
    if (rateCfg?.current_exchange_rate_bs) {
      setExchangeRate(rateCfg.current_exchange_rate_bs);
    }
    if (inv.length > 0) {
      setTransferProduct(inv[0].id);
    }
  };

  const toggleViewMode = (mode: 'list' | 'cards') => {
    setViewMode(mode);
    localStorage.setItem('xion_inventory_view', mode);
  };

  // Open Product Modal (New or Edit)
  const handleOpenProductModal = (prod?: ProductInventory) => {
    if (prod) {
      setEditingProduct(prod);
      setFormSku(prod.sku);
      setFormBarcode(prod.barcode);
      setFormName(prod.name);
      setFormDescription(prod.description || '');
      setFormCategory(prod.category || 'General');
      setFormCostPrice(prod.cost_price.toString());
      setFormSalePrice(prod.sale_price.toString());
      setFormWholesalePrice((prod.wholesale_price || 0).toString());
      setFormPackageQty((prod.package_quantity || 1).toString());
      setFormProductType(prod.product_type || 'physical');
      setFormTaxType(prod.tax_type || 'none');
      setFormUnitMeasure(prod.unit_measure || 'UND');
      setFormCurrentStock(prod.current_stock.toString());
      setFormMinStockAlert(prod.min_stock_alert.toString());
      setFormImageUrl(prod.image_url || '');
      setFormComboItems(prod.combo_items || []);
    } else {
      setEditingProduct(null);
      setFormSku(`SKU-${Date.now().toString().slice(-6)}`);
      setFormBarcode(`759${Math.floor(1000000000 + Math.random() * 9000000000)}`);
      setFormName('');
      setFormDescription('');
      setFormCategory(categories[0]?.full_path || categories[0]?.name || 'Víveres');
      setFormCostPrice('0');
      setFormSalePrice('0');
      setFormWholesalePrice('0');
      setFormPackageQty('1');
      setFormProductType('physical');
      setFormTaxType('none');
      setFormUnitMeasure('UND');
      setFormCurrentStock('0');
      setFormMinStockAlert('5');
      setFormImageUrl('');
      setFormComboItems([]);
    }
    setShowProductModal(true);
  };

  // Save Product (Create or Update)
  const handleSaveProduct = async (e: React.FormEvent) => {
    e.preventDefault();

    let computedCost = parseFloat(formCostPrice) || 0;
    if (formProductType === 'virtual' && formComboItems.length > 0) {
      computedCost = formComboItems.reduce((acc, c) => {
        const child = items.find(it => it.id === c.product_id || it.product_id === c.product_id);
        return acc + ((child?.cost_price || 0) * (c.quantity || 1));
      }, 0);
    }

    const payload: Partial<ProductInventory> = {
      sku: formSku.trim(),
      barcode: formBarcode.trim(),
      name: formName.trim(),
      description: formDescription.trim(),
      category: formCategory,
      cost_price: computedCost,
      sale_price: parseFloat(formSalePrice) || 0,
      wholesale_price: parseFloat(formWholesalePrice) || 0,
      package_quantity: parseInt(formPackageQty) || 1,
      product_type: formProductType,
      tax_type: formTaxType,
      unit_measure: formUnitMeasure.trim() || 'UND',
      current_stock: parseFloat(formCurrentStock) || 0,
      min_stock_alert: parseFloat(formMinStockAlert) || 5,
      image_url: formImageUrl.trim(),
      combo_items: formProductType === 'virtual' ? formComboItems : [],
      branch_id: selectedBranch !== 'all' ? selectedBranch : 'branch-1'
    };

    if (editingProduct) {
      const updated = await api.updateProduct(editingProduct.id, payload);
      setItems(items.map(p => p.id === editingProduct.id ? updated : p));
    } else {
      const created = await api.createProduct(payload);
      setItems([created, ...items]);
    }

    setShowProductModal(false);
  };

  // Delete Product
  const handleDeleteProduct = async (id: string) => {
    if (confirm('¿Estás seguro de eliminar este producto del catálogo maestro?')) {
      await api.deleteProduct(id);
      setItems(items.filter(p => p.id !== id && p.product_id !== id));
    }
  };

  // Toggle Product Visibility in Public Web Catalog
  const handleToggleCatalogVisibility = async (item: ProductInventory) => {
    const nextVisible = item.show_in_catalog === false ? true : false;
    setItems(prev => prev.map(p => (p.id === item.id ? { ...p, show_in_catalog: nextVisible } : p)));
    try {
      await api.bulkUpdateCatalogVisibility([item.id], nextVisible);
    } catch {
      setItems(prev => prev.map(p => (p.id === item.id ? { ...p, show_in_catalog: !nextVisible } : p)));
    }
  };

  // Shrinkage Submit
  const handleSaveShrinkage = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!shrinkageProduct) return;
    const qty = parseFloat(shrinkageQty);
    if (!qty || qty <= 0) return;

    await api.registerShrinkage({
      product_id: shrinkageProduct.id,
      product_name: shrinkageProduct.name,
      branch_id: selectedBranch !== 'all' ? selectedBranch : 'branch-1',
      quantity: qty,
      reason: shrinkageReason,
      justification: shrinkageNote
    });

    setItems(items.map(p => {
      if (p.id === shrinkageProduct.id) {
        return { ...p, current_stock: Math.max(0, p.current_stock - qty) };
      }
      return p;
    }));

    setShowShrinkageModal(false);
    setShrinkageQty('');
    setShrinkageNote('');
  };

  // Transfer Submit
  const handleSaveTransfer = async (e: React.FormEvent) => {
    e.preventDefault();
    const qty = parseFloat(transferQty);
    if (!qty || qty <= 0 || !transferProduct) return;

    await api.createTransfer({
      origin_branch_id: transferOrigin,
      destination_branch_id: transferDestination,
      product_id: transferProduct,
      quantity: qty,
      notes: transferNote
    });

    setItems(items.map(p => {
      if (p.id === transferProduct) {
        return { ...p, current_stock: Math.max(0, p.current_stock - qty) };
      }
      return p;
    }));

    setShowTransferModal(false);
    setTransferNote('');
  };

  // Open Direct Stock Adjustment Modal
  const handleOpenAdjustModal = (product?: ProductInventory) => {
    const target = product || items[0] || null;
    setAdjustingProduct(target);
    setAdjustValue(target ? target.current_stock.toString() : '0');
    setAdjustMode('NEW_QUANTITY');
    setAdjustReason('Inventario Físico / Conteo');
    setAdjustNotes('');
    setShowAdjustModal(true);
  };

  // Submit Stock Adjustment
  const handleAdjustSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!adjustingProduct) return;
    const val = parseFloat(adjustValue);
    if (isNaN(val)) return;

    const dto: StockAdjustmentDTO = {
      product_id: adjustingProduct.id,
      branch_id: adjustingProduct.branch_id,
      reason: adjustReason,
      justification: adjustNotes,
      notes: adjustNotes
    };

    if (adjustMode === 'NEW_QUANTITY') {
      dto.new_stock = Math.max(0, val);
      dto.new_quantity = Math.max(0, val);
    } else {
      dto.quantity_change = val;
      dto.new_stock = Math.max(0, adjustingProduct.current_stock + val);
      dto.new_quantity = Math.max(0, adjustingProduct.current_stock + val);
    }

    await api.adjustStock(dto);
    await loadData();
    setShowAdjustModal(false);
    setAdjustingProduct(null);
  };

  // Category Creation Submit
  const handleCreateCategory = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newCatName.trim()) return;
    const created = await api.createCategory({
      name: newCatName.trim(),
      parent_id: newCatParentId || undefined,
      description: newCatDesc.trim()
    });
    setCategories(prev => [...prev, created]);
    setFormCategory(created.full_path || created.name);
    setShowCategoryModal(false);
    setNewCatName('');
    setNewCatParentId('');
    setNewCatDesc('');
  };

  // Excel Export (Plantilla Oficial 14 Campos TRIAK POS + columnas secundarias activas)
  const handleExportExcel = () => {
    const secondaryCols = enabledCurrencies.filter((c) => c !== baseCurrency);
    const headers = [
      'SKU', 'CodigoBarras', 'Nombre', 'Descripcion', 'Categoria',
      'Costo_USD', 'PrecioVenta_USD', 'PrecioMayorista_USD', 'UnidadesPaquete',
      'StockInicial', 'AlertaStock', 'TipoProducto', 'RegimenFiscal', 'UnidadMedida',
      ...secondaryCols.map((c) => `Precio_${c}`)
    ];
    const lastColIdx = headers.length - 1;
    const aoa: any[][] = [
      [`TRIAK POS — INVENTARIO EXPORTADO (Moneda base: ${baseCurrency})`],
      ['Las primeras 14 columnas mantienen el formato oficial para volver a cargar el archivo.'],
      headers,
      ...items.map(p => {
        const sale = Number(p.sale_price || 0);
        return [
          p.sku || '',
          p.barcode || '',
          p.name || '',
          p.description || '',
          p.category || 'General',
          Number(p.cost_price || 0),
          sale,
          Number(p.wholesale_price || 0),
          Number(p.package_quantity || 1),
          Number(p.current_stock || 0),
          Number(p.min_stock_alert || 0),
          p.product_type === 'service' ? 'Servicio' : 'Fisico',
          p.tax_type === 'vat' ? 'IVA' : p.tax_type === 'islr' ? 'ISLR' : 'Exento',
          (p.unit_measure || 'UND').toUpperCase(),
          ...secondaryCols.map((c) => (c === 'COP' ? Math.round(convertTo(sale, c)) : Number(convertTo(sale, c).toFixed(2))))
        ];
      })
    ];
    const ws = XLSX.utils.aoa_to_sheet(aoa);
    ws['!merges'] = [{ s: { r: 0, c: 0 }, e: { r: 0, c: lastColIdx } }, { s: { r: 1, c: 0 }, e: { r: 1, c: lastColIdx } }];
    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, ws, 'Plantilla_Inventario');
    XLSX.writeFile(wb, `Inventario_TRIAK_${new Date().toISOString().split('T')[0]}.xlsx`);
  };

  // Excel Download Template (Exacta Plantilla Oficial 14 Campos + Hoja Instrucciones)
  const handleDownloadTemplate = () => {
    const headers = [
      'SKU', 'CodigoBarras', 'Nombre', 'Descripcion', 'Categoria',
      'Costo_USD', 'PrecioVenta_USD', 'PrecioMayorista_USD', 'UnidadesPaquete',
      'StockInicial', 'AlertaStock', 'TipoProducto', 'RegimenFiscal', 'UnidadMedida'
    ];
    const sheet1Data: any[][] = [
      ['TRIAK POS — PLANTILLA OFICIAL DE CARGA MASIVA DE INVENTARIO'],
      ['Completa tus productos a partir de la fila 4. Al subir este archivo se abrirá el módulo de precarga para revisar y editar antes de guardar.'],
      headers,
      ['BEB-001', '759100100101', 'Refresco Cola 2L', 'Botella PET retornable 2 litros', 'Bebidas', 1.25, 2.00, 1.75, 6, 48, 12, 'Fisico', 'IVA', 'UND'],
      ['VIV-002', '759100200202', 'Harina de Maíz Precocida 1kg', 'Harina blanca enriquecida', 'Víveres', 0.95, 1.35, 1.20, 20, 100, 20, 'Fisico', 'Exento', 'KG'],
      ['SRV-003', '', 'Servicio de Delivery Urbano', 'Entrega estándar dentro de la ciudad', 'Servicios', 0.00, 3.00, 0.00, 1, 0, 0, 'Servicio', 'Exento', 'UND']
    ];
    const ws1 = XLSX.utils.aoa_to_sheet(sheet1Data);
    ws1['!merges'] = [{ s: { r: 0, c: 0 }, e: { r: 0, c: 13 } }, { s: { r: 1, c: 0 }, e: { r: 1, c: 13 } }];

    const instructionsData: any[][] = [
      ['GUÍA DE CAMPOS — IMPORTACIÓN DE INVENTARIO TRIAK POS'],
      ['Columna', 'Requisito', 'Tipo', 'Ejemplo / Valores', 'Descripción'],
      ['SKU', 'Obligatorio (mín. 3 car.)', 'Texto único', 'BEB-001', 'Código interno único del producto. No puede repetirse.'],
      ['CodigoBarras', 'Opcional', 'Texto numérico', '759100100101', 'Código EAN/UPC escaneable con lector láser.'],
      ['Nombre', 'Obligatorio (mín. 2 car.)', 'Texto', 'Refresco Cola 2L', 'Nombre comercial visible en caja y tickets.'],
      ['Descripcion', 'Opcional', 'Texto', 'Botella PET 2L', 'Detalle adicional o presentación del producto.'],
      ['Categoria', 'Opcional', 'Texto', 'Bebidas', 'Nombre de categoría para organizar y filtrar.'],
      ['Costo_USD', 'Obligatorio (>= 0)', 'Número decimal', '1.25', 'Costo de adquisición en dólares (para margen y Movimientos).'],
      ['PrecioVenta_USD', 'Obligatorio (> 0)', 'Número decimal', '2.00', 'Precio de venta al detal en USD.'],
      ['PrecioMayorista_USD', 'Opcional (>= 0)', 'Número decimal', '1.75', 'Precio especial al mayor (0 si no aplica).'],
      ['UnidadesPaquete', 'Opcional (>= 1)', 'Entero', '6', 'Unidades por bulto/paquete para venta al mayor.'],
      ['StockInicial', 'Opcional (>= 0)', 'Número', '48', 'Existencia inicial física; genera asiento Movimientos IN automático.'],
      ['AlertaStock', 'Opcional (>= 0)', 'Número', '12', 'Umbral mínimo para activar alerta de reposición.'],
      ['TipoProducto', 'Obligatorio', 'Lista desplegable', 'Fisico | Servicio', 'Fisico controla inventario; Servicio no descuenta stock.'],
      ['RegimenFiscal', 'Obligatorio', 'Lista desplegable', 'Exento | IVA | ISLR', 'Régimen tributario aplicable al producto.'],
      ['UnidadMedida', 'Obligatorio', 'Lista desplegable', 'UND | KG | LT | CAJA | PAQ', 'Unidad de comercialización en caja.']
    ];
    const ws2 = XLSX.utils.aoa_to_sheet(instructionsData);
    ws2['!merges'] = [{ s: { r: 0, c: 0 }, e: { r: 0, c: 4 } }];

    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, ws1, 'Plantilla_Inventario');
    XLSX.utils.book_append_sheet(wb, ws2, 'Instrucciones');
    XLSX.writeFile(wb, 'Plantilla_Inventario_TRIAK_POS.xlsx');
  };

  const parseExcelCurrency = (val: any, fallback = 0): number => {
    if (val === undefined || val === null || val === '') return fallback;
    if (typeof val === 'number') return Number.isFinite(val) ? val : fallback;
    const cleaned = String(val).replace(/[$BsUSD\s]/gi, '').replace(/,(?=\d{3}\b)/g, '').replace(',', '.');
    const num = Number(cleaned);
    return Number.isFinite(num) ? num : fallback;
  };

  // Excel File Upload & Parser (soporta encabezados en fila 3 de Plantilla_Inventario o fila 1)
  const handleFileUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    setImportError('');
    setImportSuccessMsg('');
    const file = e.target.files?.[0];
    if (!file) return;

    const reader = new FileReader();
    reader.onload = (evt) => {
      try {
        const bstr = evt.target?.result;
        const wb = XLSX.read(bstr, { type: 'binary' });
        const wsname = wb.SheetNames.find(n => n.toLowerCase().includes('plantilla') || n.toLowerCase().includes('inventario')) || wb.SheetNames[0];
        const ws = wb.Sheets[wsname];
        const matrix = XLSX.utils.sheet_to_json<any[]>(ws, { header: 1, defval: '' });

        // Detectar fila de encabezados (fila 3 en plantilla oficial o fila 1 en hojas simples)
        const headerRowIndex = matrix.findIndex(row =>
          Array.isArray(row) && row.some(cell => String(cell || '').trim().toUpperCase() === 'SKU')
        );
        const startIdx = headerRowIndex >= 0 ? headerRowIndex : 0;
        const rawHeaders = (matrix[startIdx] || []).map(h => String(h || '').trim());
        const dataRows = matrix.slice(startIdx + 1).filter(row =>
          Array.isArray(row) && row.some(cell => String(cell ?? '').trim() !== '')
        );

        const normalized = dataRows.map(row => {
          const obj: Record<string, any> = {};
          rawHeaders.forEach((h, i) => {
            if (h) obj[h] = row[i];
          });
          return {
            SKU: String(obj['SKU'] ?? obj['sku'] ?? '').trim(),
            CodigoBarras: String(obj['CodigoBarras'] ?? obj['Código de Barras'] ?? obj['barcode'] ?? '').trim(),
            Nombre: String(obj['Nombre'] ?? obj['Nombre del Producto'] ?? obj['name'] ?? '').trim(),
            Descripcion: String(obj['Descripcion'] ?? obj['Descripción'] ?? obj['description'] ?? '').trim(),
            Categoria: String(obj['Categoria'] ?? obj['Categoría'] ?? obj['category'] ?? 'General').trim() || 'General',
            Costo_USD: parseExcelCurrency(obj['Costo_USD'] ?? obj['Costo USD'] ?? obj['cost_price'], 0),
            PrecioVenta_USD: parseExcelCurrency(obj['PrecioVenta_USD'] ?? obj['Precio Venta USD'] ?? obj['sale_price'], 0),
            PrecioMayorista_USD: parseExcelCurrency(obj['PrecioMayorista_USD'] ?? obj['Precio Mayorista USD'] ?? obj['wholesale_price'], 0),
            UnidadesPaquete: Math.max(1, Math.round(parseExcelCurrency(obj['UnidadesPaquete'] ?? obj['Cantidad por Bulto'] ?? obj['package_quantity'], 1))),
            StockInicial: parseExcelCurrency(obj['StockInicial'] ?? obj['Stock Actual'] ?? obj['current_stock'], 0),
            AlertaStock: parseExcelCurrency(obj['AlertaStock'] ?? obj['Alerta Stock Mínimo'] ?? obj['min_stock_alert'], 5),
            TipoProducto: (() => {
              const rawT = String(obj['TipoProducto'] ?? obj['Tipo'] ?? obj['product_type'] ?? 'Fisico').trim().toLowerCase();
              return rawT === 'servicio' || rawT === 'service' ? 'Servicio' : 'Fisico';
            })(),
            RegimenFiscal: (() => {
              const rawTax = String(obj['RegimenFiscal'] ?? obj['tax_type'] ?? 'Exento').trim().toLowerCase();
              if (rawTax === 'iva' || rawTax === 'vat') return 'IVA';
              if (rawTax === 'islr') return 'ISLR';
              return 'Exento';
            })(),
            UnidadMedida: String(obj['UnidadMedida'] ?? obj['Unidad Medida'] ?? obj['unit_measure'] ?? 'UND').trim().toUpperCase() || 'UND'
          };
        });

        if (normalized.length === 0) {
          setImportError('El archivo no contiene filas válidas de productos.');
          return;
        }
        setImportPreview(normalized);
      } catch (err: any) {
        setImportError('No se pudo procesar el archivo Excel: ' + (err.message || 'error desconocido'));
      }
    };
    reader.readAsBinaryString(file);
  };

  const handleUpdatePreviewRow = (index: number, field: string, value: any) => {
    setImportPreview(prev => prev.map((row, i) => (i === index ? { ...row, [field]: value } : row)));
  };

  const handleRemovePreviewRow = (index: number) => {
    setImportPreview(prev => prev.filter((_, i) => i !== index));
  };

  // Confirm Excel Import (Atómico "Todo o Nada" vía /api/v1/inventory/products/bulk-import)
  const handleConfirmImport = async () => {
    if (importPreview.length === 0) return;
    setIsImporting(true);
    setImportError('');
    try {
      const result = await api.bulkImportProducts(importPreview, selectedBranch);
      await loadData();
      setImportSuccessMsg(
        `¡Importación completada! ${result.imported_count} productos creados (${result.kardex_entries_created} entradas registradas).`
      );
      setImportPreview([]);
      setTimeout(() => {
        setShowExcelModal(false);
        setImportSuccessMsg('');
      }, 1800);
    } catch (err: any) {
      setImportError(err.message || 'Error guardando productos.');
    } finally {
      setIsImporting(false);
    }
  };

  // Filter calculations
  const categoriesList = ['ALL', ...Array.from(new Set([
    ...categories.map(c => c.full_path || c.name),
    ...items.map(i => i.category || 'General')
  ]))];

  const filteredItems = items.filter(i => {
    const matchesSearch = 
      i.name.toLowerCase().includes(searchTerm.toLowerCase()) || 
      i.barcode.includes(searchTerm) || 
      i.sku.toLowerCase().includes(searchTerm.toLowerCase()) ||
      (i.category || '').toLowerCase().includes(searchTerm.toLowerCase());
    
    const matchesCategory = categoryFilter === 'ALL' || (i.category || 'General') === categoryFilter;
    const matchesBranch = selectedBranch === 'all' || !i.branch_id || i.branch_id === selectedBranch;

    let matchesStatus = true;
    if (stockStatusFilter === 'OPTIMAL') matchesStatus = i.current_stock > i.min_stock_alert;
    if (stockStatusFilter === 'LOW') matchesStatus = i.current_stock > 0 && i.current_stock <= i.min_stock_alert;
    if (stockStatusFilter === 'OUT') matchesStatus = i.current_stock <= 0;

    return matchesSearch && matchesCategory && matchesBranch && matchesStatus;
  });

  useEffect(() => {
    setPage(1);
  }, [searchTerm, categoryFilter, selectedBranch, stockStatusFilter]);

  const paginatedItems = filteredItems.slice((page - 1) * pageSize, page * pageSize);

  // KPI calculations
  const totalProductsCount = items.length;
  const lowStockCount = items.filter(i => i.current_stock > 0 && i.current_stock <= i.min_stock_alert).length;
  const outOfStockCount = items.filter(i => i.current_stock <= 0).length;
  const totalInventoryValueUSD = items.reduce((sum, i) => sum + (i.cost_price * i.current_stock), 0);

  // Profit Margin calculations for form
  const parsedCost = parseFloat(formCostPrice) || 0;
  const parsedPrice = parseFloat(formSalePrice) || 0;
  const marginPct = parsedPrice > 0 ? (((parsedPrice - parsedCost) / parsedPrice) * 100).toFixed(1) : '0';
  const grossProfit = parsedPrice > parsedCost ? (parsedPrice - parsedCost).toFixed(2) : '0.00';

  return (
    <div className="space-y-4 sm:space-y-6">
      {/* Top Header */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 sm:gap-4 glass-panel p-3.5 sm:p-4 rounded-xl sm:rounded-2xl">
        <div>
          <h3 className="text-sm sm:text-base font-bold text-slate-100 flex items-center gap-2">
            <Package className="w-4 h-4 sm:w-5 sm:h-5 text-cyan-400 shrink-0" />
            <span>Inventario y Existencias</span>
          </h3>
          <p className="text-[11px] sm:text-xs text-slate-400 hidden xs:block">
            Catálogo maestro, recetas para combos virtuales, mermas, ajustes de inventario y traslados
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 w-full sm:w-auto">
          <button 
            onClick={() => setShowExcelModal(true)}
            className="flex items-center gap-1 px-2.5 py-1.5 sm:px-3 sm:py-2 rounded-lg sm:rounded-xl bg-slate-900 border border-slate-700/60 hover:bg-slate-800 text-slate-300 text-xs font-semibold transition-all"
            title="Importar y Exportar Catálogo Excel"
          >
            <FileSpreadsheet className="w-3.5 h-3.5 text-emerald-400" />
            <span>Excel</span>
          </button>

          <button 
            onClick={() => handleOpenAdjustModal()}
            className="flex items-center gap-1 px-2.5 py-1.5 sm:px-3 sm:py-2 rounded-lg sm:rounded-xl bg-slate-900 border border-slate-700/60 hover:bg-slate-800 text-slate-300 text-xs font-semibold transition-all"
            title="Ajuste Directo de Stock"
          >
            <SlidersHorizontal className="w-3.5 h-3.5 text-amber-400" />
            <span>Ajustar</span>
          </button>

          <button 
            onClick={() => setShowCategoryModal(true)}
            className="flex items-center gap-1 px-2.5 py-1.5 sm:px-3 sm:py-2 rounded-lg sm:rounded-xl bg-slate-900 border border-slate-700/60 hover:bg-slate-800 text-slate-300 text-xs font-semibold transition-all"
            title="Gestionar Categorías Jerárquicas"
          >
            <FolderTree className="w-3.5 h-3.5 text-indigo-400" />
            <span>Categorías</span>
          </button>

          <button 
            onClick={() => setShowTransferModal(true)}
            className="flex items-center gap-1 px-2.5 py-1.5 sm:px-3 sm:py-2 rounded-lg sm:rounded-xl bg-slate-900 border border-slate-700/60 hover:bg-slate-800 text-slate-300 text-xs font-semibold transition-all"
            title="Traslado entre Sucursales"
          >
            <ArrowRightLeft className="w-3.5 h-3.5 text-blue-400" />
            <span>Traslado</span>
          </button>

          <button 
            onClick={() => handleOpenMovimientos()}
            className="flex items-center gap-1 px-2.5 py-1.5 sm:px-3 sm:py-2 rounded-lg sm:rounded-xl bg-slate-900 border border-slate-700/60 hover:bg-slate-800 text-slate-300 text-xs font-semibold transition-all"
            title="Historial de Movimientos Movimientos"
          >
            <History className="w-3.5 h-3.5 text-purple-400" />
            <span>Movimientos</span>
          </button>

          <button 
            onClick={() => handleOpenProductModal()}
            className="flex items-center gap-1 px-3 py-1.5 sm:px-4 sm:py-2 rounded-lg sm:rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-white font-semibold text-xs shadow-md shadow-cyan-500/20 transition-all"
          >
            <Plus className="w-3.5 h-3.5 sm:w-4 sm:h-4" />
            <span>Nuevo Producto</span>
          </button>
        </div>
      </div>

      {/* KPI Cards Row */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-2.5 sm:gap-4">
        <div className="glass-panel p-3 sm:p-4 rounded-xl sm:rounded-2xl border border-slate-800 flex items-center gap-2.5 sm:gap-3">
          <div className="p-2 sm:p-2.5 rounded-lg sm:rounded-xl bg-cyan-500/10 text-cyan-400 border border-cyan-500/20 shrink-0">
            <Boxes className="w-4 h-4 sm:w-5 sm:h-5" />
          </div>
          <div className="min-w-0">
            <div className="text-[10px] sm:text-[11px] text-slate-400 font-medium truncate">Total Artículos</div>
            <div className="text-base sm:text-xl font-bold text-slate-100 truncate">{totalProductsCount}</div>
          </div>
        </div>

        <div className="glass-panel p-3 sm:p-4 rounded-xl sm:rounded-2xl border border-slate-800 flex items-center gap-2.5 sm:gap-3">
          <div className="p-2 sm:p-2.5 rounded-lg sm:rounded-xl bg-amber-500/10 text-amber-400 border border-amber-500/20 shrink-0">
            <AlertTriangle className="w-4 h-4 sm:w-5 sm:h-5" />
          </div>
          <div className="min-w-0">
            <div className="text-[10px] sm:text-[11px] text-slate-400 font-medium truncate">Stock Mínimo</div>
            <div className="text-base sm:text-xl font-bold text-amber-400 truncate">{lowStockCount}</div>
          </div>
        </div>

        <div className="glass-panel p-3 sm:p-4 rounded-xl sm:rounded-2xl border border-slate-800 flex items-center gap-2.5 sm:gap-3">
          <div className="p-2 sm:p-2.5 rounded-lg sm:rounded-xl bg-rose-500/10 text-rose-400 border border-rose-500/20 shrink-0">
            <TrendingDown className="w-4 h-4 sm:w-5 sm:h-5" />
          </div>
          <div className="min-w-0">
            <div className="text-[10px] sm:text-[11px] text-slate-400 font-medium truncate">Agotados</div>
            <div className="text-base sm:text-xl font-bold text-rose-400 truncate">{outOfStockCount}</div>
          </div>
        </div>

        <div className="glass-panel p-3 sm:p-4 rounded-xl sm:rounded-2xl border border-slate-800 flex items-center gap-2.5 sm:gap-3">
          <div className="p-2 sm:p-2.5 rounded-lg sm:rounded-xl bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 shrink-0">
            <DollarSign className="w-4 h-4 sm:w-5 sm:h-5" />
          </div>
          <div className="min-w-0">
            <div className="text-[10px] sm:text-[11px] text-slate-400 font-medium truncate">Valorización</div>
            <div className="text-base sm:text-xl font-bold text-emerald-400 font-mono truncate">
              {formatBase(totalInventoryValueUSD)}
            </div>
            {formatSecondaries(totalInventoryValueUSD) && (
              <div className="text-[10px] text-slate-500 font-mono truncate">
                ≈ {formatSecondaries(totalInventoryValueUSD)}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Toolbar & Filters */}
      <div className="glass-panel p-3 sm:p-4 rounded-xl sm:rounded-2xl border border-slate-800 flex flex-col md:flex-row gap-3 items-stretch md:items-center justify-between">
        <div className="flex-1 flex flex-col sm:flex-row gap-2 sm:gap-3">
          {/* Search Bar */}
          <div className="relative flex-1">
            <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
            <input 
              type="text" 
              placeholder="Buscar producto o código..." 
              value={searchTerm} 
              onChange={e => setSearchTerm(e.target.value)}
              className="w-full pl-9 pr-3 py-2 bg-slate-900 border border-slate-800 rounded-xl text-xs text-slate-200 placeholder:text-slate-500 focus:outline-none focus:border-cyan-500/50"
            />
          </div>

          {/* Category Filter */}
          <div className="flex items-center gap-2">
            <select 
              value={categoryFilter} 
              onChange={e => setCategoryFilter(e.target.value)}
              className="bg-slate-900 border border-slate-800 rounded-xl px-3 py-2 text-xs text-slate-300 focus:outline-none focus:border-cyan-500/50"
            >
              {categoriesList.map(cat => (
                <option key={cat} value={cat}>
                  {cat === 'ALL' ? 'Todas las Categorías' : cat}
                </option>
              ))}
            </select>
          </div>

          {/* Branch Filter */}
          <div className="flex items-center gap-2">
            <select 
              value={selectedBranch} 
              onChange={e => setSelectedBranch(e.target.value)}
              className="bg-slate-900 border border-slate-800 rounded-xl px-3 py-2 text-xs text-slate-300 focus:outline-none focus:border-cyan-500/50"
            >
              <option value="all">Todas las Sedes</option>
              {branches.map(b => (
                <option key={b.id} value={b.id}>{b.name}</option>
              ))}
            </select>
          </div>
        </div>

        {/* View Mode Switcher & Status Filter */}
        <div className="flex items-center justify-between sm:justify-end gap-2 border-t md:border-t-0 pt-2 md:pt-0 border-slate-800">
          <div className="flex bg-slate-900 p-1 rounded-xl border border-slate-800 text-xs">
            <button 
              onClick={() => setStockStatusFilter('ALL')} 
              className={`px-2.5 py-1 rounded-lg font-medium transition-all ${stockStatusFilter === 'ALL' ? 'bg-cyan-500/20 text-cyan-400' : 'text-slate-400'}`}
            >
              Todos
            </button>
            <button 
              onClick={() => setStockStatusFilter('OPTIMAL')} 
              className={`px-2.5 py-1 rounded-lg font-medium transition-all ${stockStatusFilter === 'OPTIMAL' ? 'bg-emerald-500/20 text-emerald-400' : 'text-slate-400'}`}
            >
              Óptimos
            </button>
            <button 
              onClick={() => setStockStatusFilter('LOW')} 
              className={`px-2.5 py-1 rounded-lg font-medium transition-all ${stockStatusFilter === 'LOW' ? 'bg-amber-500/20 text-amber-400' : 'text-slate-400'}`}
            >
              Bajos
            </button>
            <button 
              onClick={() => setStockStatusFilter('OUT')} 
              className={`px-2.5 py-1 rounded-lg font-medium transition-all ${stockStatusFilter === 'OUT' ? 'bg-rose-500/20 text-rose-400' : 'text-slate-400'}`}
            >
              Agotados
            </button>
          </div>

          <div className="flex bg-slate-900 p-1 rounded-xl border border-slate-800">
            <button 
              onClick={() => toggleViewMode('list')}
              className={`p-1.5 rounded-lg transition-all ${viewMode === 'list' ? 'bg-cyan-500/20 text-cyan-400' : 'text-slate-400'}`}
              title="Vista de Lista"
            >
              <List className="w-4 h-4" />
            </button>
            <button 
              onClick={() => toggleViewMode('cards')}
              className={`p-1.5 rounded-lg transition-all ${viewMode === 'cards' ? 'bg-cyan-500/20 text-cyan-400' : 'text-slate-400'}`}
              title="Vista de Tarjetas / Cuadrícula"
            >
              <LayoutGrid className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>

      {/* Main Content: Table or Cards */}
      {viewMode === 'list' ? (
        <div className="glass-panel rounded-2xl border border-slate-800 overflow-x-auto">
          <table className="w-full text-left text-xs text-slate-300">
            <thead className="bg-slate-900/80 uppercase tracking-wider text-[11px] text-slate-400 border-b border-slate-800">
              <tr>
                <th className="p-3.5">SKU / Código</th>
                <th className="p-3.5">Producto</th>
                <th className="p-3.5">Categoría</th>
                <th className="p-3.5">Costo</th>
                <th className="p-3.5">Precio Detal</th>
                <th className="p-3.5">Margen</th>
                <th className="p-3.5">Stock</th>
                <th className="p-3.5 text-right">Acciones</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 font-medium">
              {paginatedItems.map((item) => {
                const margin = item.sale_price > 0 
                  ? (((item.sale_price - item.cost_price) / item.sale_price) * 100).toFixed(0) 
                  : '0';
                const isOutOfStock = item.current_stock <= 0;
                const isLowStock = !isOutOfStock && item.current_stock <= item.min_stock_alert;

                return (
                  <tr key={item.id} className="hover:bg-slate-900/40 transition-colors">
                    <td className="p-3.5 font-mono">
                      <div className="text-cyan-400 font-bold">{item.sku}</div>
                      <div className="text-[10px] text-slate-500">{item.barcode}</div>
                    </td>
                    <td className="p-3.5">
                      <div className="flex items-center gap-2.5">
                        {item.image_url && !item.image_url.startsWith('blob:') ? (
                          <img src={resolveImageUrl(item.image_url, 'thumb') || item.image_url} alt={item.name} className="w-9 h-9 rounded-lg object-cover border border-slate-800 shrink-0" onError={(e) => { const t = e.currentTarget; const fallback = resolveImageUrl(item.image_url!, 'medium') || item.image_url!; if (t.src !== fallback) t.src = fallback; else t.style.display='none'; }} />
                        ) : (
                          <div className="w-9 h-9 rounded-lg bg-slate-900 border border-slate-800 flex items-center justify-center shrink-0 text-slate-500">
                            <Package className="w-4 h-4" />
                          </div>
                        )}
                        <div>
                          <div className="font-bold text-slate-100 flex items-center gap-1.5">
                            {item.name}
                            {item.product_type === 'virtual' && (
                              <span className="px-1.5 py-0.5 rounded text-[9px] font-bold bg-purple-500/20 text-purple-400 border border-purple-500/30">
                                COMBO
                              </span>
                            )}
                          </div>
                          <div className="text-[11px] text-slate-400 truncate max-w-xs">{item.description || 'Sin descripción'}</div>
                        </div>
                      </div>
                    </td>
                    <td className="p-3.5">
                      <span className="inline-block px-2 py-0.5 rounded-lg text-xs font-semibold bg-slate-900 text-slate-300 border border-slate-800">
                        {item.category || 'General'}
                      </span>
                    </td>
                    <td className="p-3.5 text-xs text-slate-400 font-mono">{formatBase(item.cost_price)}</td>
                    <td className="p-3.5 font-semibold text-slate-100">
                      <div className="font-mono">{formatBase(item.sale_price)}</div>
                      {formatSecondaries(item.sale_price) && (
                        <div className="text-[10px] text-slate-400 font-mono">{formatSecondaries(item.sale_price)}</div>
                      )}
                    </td>
                    <td className="p-3.5 text-xs font-semibold text-cyan-400">
                      {margin}%
                    </td>
                    <td className="p-3.5">
                      <div className="flex items-center gap-2">
                        <span className="font-bold text-slate-100 font-mono">{item.current_stock} {item.unit_measure || 'UND'}</span>
                        {isOutOfStock ? (
                          <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-rose-500/10 text-rose-400 border border-rose-500/30">
                            Agotado
                          </span>
                        ) : isLowStock ? (
                          <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-500/10 text-amber-400 border border-amber-500/30">
                            Bajo
                          </span>
                        ) : (
                          <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-500/10 text-emerald-400 border border-emerald-500/30">
                            Óptimo
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="p-3.5 text-right">
                      <div className="flex items-center justify-end gap-1.5">
                        <button
                          onClick={() => handleOpenAdjustModal(item)}
                          className="p-1.5 rounded-lg bg-slate-900 border border-slate-800 hover:border-blue-500/50 text-slate-400 hover:text-blue-400 transition-all"
                          title="Ajuste de Stock con Justificación"
                        >
                          <SlidersHorizontal className="w-3.5 h-3.5" />
                        </button>
                        <button
                          onClick={() => {
                            setShrinkageProduct(item);
                            setShowShrinkageModal(true);
                          }}
                          className="p-1.5 rounded-lg bg-slate-900 border border-slate-800 hover:border-amber-500/50 text-slate-400 hover:text-amber-400 transition-all"
                          title="Registrar Merma"
                        >
                          <TrendingDown className="w-3.5 h-3.5" />
                        </button>
                        <button
                          onClick={() => handleOpenMovimientos(item)}
                          className="p-1.5 rounded-lg bg-slate-900 border border-slate-800 hover:border-purple-500/50 text-slate-400 hover:text-purple-400 transition-all"
                          title="Ver Movimientos Movimientos"
                        >
                          <History className="w-3.5 h-3.5" />
                        </button>
                        <button
                          onClick={() => handleOpenProductModal(item)}
                          className="p-1.5 rounded-lg bg-slate-900 border border-slate-800 hover:border-cyan-500/50 text-slate-400 hover:text-cyan-400 transition-all"
                          title="Editar Producto"
                        >
                          <Edit className="w-3.5 h-3.5" />
                        </button>
                        <button
                          onClick={() => handleToggleCatalogVisibility(item)}
                          className={`p-1.5 rounded-lg border transition-all ${
                            item.show_in_catalog === false
                              ? 'bg-slate-900 border-slate-800 text-slate-600 hover:text-cyan-400 hover:border-cyan-500/40'
                              : 'bg-cyan-500/10 border-cyan-500/30 text-cyan-400 hover:bg-cyan-500/20'
                          }`}
                          title={item.show_in_catalog === false ? 'Oculto en Catálogo Web (clic para mostrar)' : 'Visible en Catálogo Web (clic para ocultar)'}
                        >
                          {item.show_in_catalog === false ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
                        </button>
                        <button
                          onClick={() => handleDeleteProduct(item.id)}
                          className="p-1.5 rounded-lg bg-slate-900 border border-slate-800 hover:border-rose-500/50 text-slate-400 hover:text-rose-400 transition-all"
                          title="Eliminar Producto"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <PaginationBar
            page={page}
            pageSize={pageSize}
            totalItems={filteredItems.length}
            itemLabel="productos"
            onPageChange={setPage}
            onPageSizeChange={setPageSize}
          />
        </div>
      ) : (
        /* Cards Grid View */
        <div className="space-y-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4">
          {paginatedItems.map((item) => {
            const isOutOfStock = item.current_stock <= 0;
            const isLowStock = !isOutOfStock && item.current_stock <= item.min_stock_alert;

            return (
              <div key={item.id} className="glass-panel p-4 rounded-2xl border border-slate-800 flex flex-col justify-between hover:border-cyan-500/30 transition-all">
                <div>
                  <div className="flex items-start justify-between gap-2 mb-3">
                    <span className="font-mono text-[10px] text-cyan-400 font-bold px-2 py-0.5 rounded-md bg-cyan-500/10 border border-cyan-500/20">
                      {item.sku}
                    </span>
                    <span className="text-[10px] text-slate-400 px-2 py-0.5 rounded-md bg-slate-900 border border-slate-800">
                      {item.category || 'General'}
                    </span>
                  </div>

                  {item.image_url && !item.image_url.startsWith('blob:') ? (
                    <div className="h-32 w-full rounded-xl overflow-hidden mb-3 bg-slate-900">
                      <img src={resolveImageUrl(item.image_url, 'medium') || item.image_url} alt={item.name} className="w-full h-full object-cover" onError={(e) => { const t = e.currentTarget; const fallback = item.image_url!; if (t.src !== fallback) t.src = fallback; else t.style.display='none'; }} />
                    </div>
                  ) : (
                    <div className="h-24 w-full rounded-xl mb-3 bg-slate-900/60 border border-slate-800/80 flex items-center justify-center text-slate-600">
                      <Package className="w-8 h-8 opacity-40" />
                    </div>
                  )}

                  <h4 className="font-bold text-slate-100 text-sm mb-1">{item.name}</h4>
                  <p className="text-[11px] text-slate-400 line-clamp-2 mb-3">{item.description || 'Sin descripción'}</p>

                  <div className="grid grid-cols-2 gap-2 text-xs mb-3 p-2 rounded-xl bg-slate-900/60 border border-slate-800">
                    <div>
                      <span className="text-[10px] text-slate-500">Costo ({baseMeta.short}):</span>
                      <div className="font-mono text-slate-300 font-semibold">{formatBase(item.cost_price)}</div>
                    </div>
                    <div>
                      <span className="text-[10px] text-slate-500">Precio Detal:</span>
                      <div className="font-mono text-emerald-400 font-bold">{formatBase(item.sale_price)}</div>
                      {formatSecondaries(item.sale_price) && (
                        <div className="font-mono text-[10px] text-slate-400 truncate">{formatSecondaries(item.sale_price)}</div>
                      )}
                    </div>
                  </div>
                </div>

                <div>
                  <div className="flex items-center justify-between text-xs mb-3 border-t border-slate-800/80 pt-2">
                    <span className="text-slate-400">Stock Actual:</span>
                    <div className="flex items-center gap-1.5 font-bold">
                      <span className="font-mono text-slate-100">{item.current_stock} {item.unit_measure || 'UND'}</span>
                      {isOutOfStock ? (
                        <span className="w-2 h-2 rounded-full bg-rose-500" title="Agotado"></span>
                      ) : isLowStock ? (
                        <span className="w-2 h-2 rounded-full bg-amber-500" title="Stock Bajo"></span>
                      ) : (
                        <span className="w-2 h-2 rounded-full bg-emerald-500" title="Óptimo"></span>
                      )}
                    </div>
                  </div>

                  <div className="flex items-center gap-1.5">
                    <button
                      onClick={() => handleOpenAdjustModal(item)}
                      className="flex-1 py-1.5 rounded-lg bg-slate-900 border border-slate-800 hover:border-blue-500/50 text-slate-300 text-xs font-semibold transition-all flex items-center justify-center gap-1"
                    >
                      <SlidersHorizontal className="w-3.5 h-3.5 text-blue-400" />
                      <span>Ajuste</span>
                    </button>
                    <button
                      onClick={() => handleOpenMovimientos(item)}
                      className="p-1.5 rounded-lg bg-slate-900 border border-slate-800 hover:border-purple-500/50 text-slate-300 hover:text-purple-400 transition-all"
                      title="Ver Movimientos Movimientos"
                    >
                      <History className="w-3.5 h-3.5" />
                    </button>
                    <button
                      onClick={() => handleOpenProductModal(item)}
                      className="p-1.5 rounded-lg bg-slate-900 border border-slate-800 hover:border-cyan-500/50 text-slate-300 hover:text-cyan-400 transition-all"
                    >
                      <Edit className="w-3.5 h-3.5" />
                    </button>
                    <button
                      onClick={() => handleToggleCatalogVisibility(item)}
                      className={`p-1.5 rounded-lg border transition-all ${
                        item.show_in_catalog === false
                          ? 'bg-slate-900 border-slate-800 text-slate-600 hover:text-cyan-400'
                          : 'bg-cyan-500/10 border-cyan-500/30 text-cyan-400 hover:bg-cyan-500/20'
                      }`}
                      title={item.show_in_catalog === false ? 'Oculto en Catálogo Web' : 'Visible en Catálogo Web'}
                    >
                      {item.show_in_catalog === false ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
                    </button>
                    <button
                      onClick={() => handleDeleteProduct(item.id)}
                      className="p-1.5 rounded-lg bg-slate-900 border border-slate-800 hover:border-rose-500/50 text-slate-300 hover:text-rose-400 transition-all"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
        <div className="rounded-2xl overflow-hidden border border-slate-800">
          <PaginationBar
            page={page}
            pageSize={pageSize}
            totalItems={filteredItems.length}
            itemLabel="productos"
            onPageChange={setPage}
            onPageSizeChange={setPageSize}
          />
        </div>
        </div>
      )}

      {/* MODAL 1: Product Add / Edit Modal */}
      {showProductModal && (
        <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-4 overflow-y-auto">
          <div className="glass-panel w-full max-w-2xl p-6 rounded-2xl border border-slate-800 space-y-4 my-8">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <h4 className="text-base font-bold text-slate-100 flex items-center gap-2">
                <Package className="w-5 h-5 text-cyan-400" />
                {editingProduct ? 'Editar Producto' : 'Registrar Nuevo Producto'}
              </h4>
              <button onClick={() => setShowProductModal(false)} className="text-slate-400 hover:text-white">
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleSaveProduct} className="space-y-4 text-xs">
              {/* Identificación */}
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label className="block text-slate-400 font-semibold mb-1">SKU *</label>
                  <input 
                    type="text" 
                    required 
                    value={formSku} 
                    onChange={e => setFormSku(e.target.value)}
                    className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-slate-100 font-mono"
                  />
                </div>
                <div>
                  <label className="block text-slate-400 font-semibold mb-1">Código de Barras</label>
                  <input 
                    type="text" 
                    value={formBarcode} 
                    onChange={e => setFormBarcode(e.target.value)}
                    className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-slate-100 font-mono"
                  />
                </div>
                <div>
                  <div className="flex items-center justify-between mb-1">
                    <label className="text-slate-400 font-semibold">Categoría</label>
                    <button 
                      type="button" 
                      onClick={() => setShowCategoryModal(true)} 
                      className="text-[10px] text-cyan-400 hover:underline"
                    >
                      + Nueva
                    </button>
                  </div>
                  <select 
                    value={formCategory} 
                    onChange={e => setFormCategory(e.target.value)}
                    className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-slate-100"
                  >
                    {categories.map(c => (
                      <option key={c.id} value={c.full_path || c.name}>
                        {c.full_path || c.name}
                      </option>
                    ))}
                    {categories.length === 0 && (
                      <option value="Víveres">Víveres</option>
                    )}
                  </select>
                </div>
              </div>

              <div>
                <label className="block text-slate-400 font-semibold mb-1">Nombre del Producto *</label>
                <input 
                  type="text" 
                  required 
                  value={formName} 
                  onChange={e => setFormName(e.target.value)}
                  placeholder="Ej: Harina Pan 1kg"
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-slate-100"
                />
              </div>

              <div>
                <label className="block text-slate-400 font-semibold mb-1">Descripción</label>
                <textarea 
                  value={formDescription} 
                  onChange={e => setFormDescription(e.target.value)}
                  rows={2}
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-slate-100"
                />
              </div>

              {/* Precios y Costos */}
              <div className="p-3 rounded-xl bg-slate-900/60 border border-slate-800 space-y-3">
                <div className="font-bold text-slate-200 text-xs flex items-center justify-between">
                  <span>Precios, Costo y Margen ({baseMeta.name})</span>
                  <span className="text-cyan-400 font-mono">Margen: {marginPct}% | Ganancia: {formatBase(Number(grossProfit))}</span>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <div>
                    <label className="block text-slate-400 mb-1">Costo ({baseMeta.short}) *</label>
                    <input 
                      type="number" 
                      step={baseCurrency === 'COP' ? '1' : '0.01'} 
                      required 
                      value={formCostPrice} 
                      onChange={e => setFormCostPrice(e.target.value)}
                      className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-slate-100 font-mono font-bold"
                    />
                  </div>
                  <div>
                    <label className="block text-slate-400 mb-1">Precio Detal ({baseMeta.short}) *</label>
                    <input 
                      type="number" 
                      step={baseCurrency === 'COP' ? '1' : '0.01'} 
                      required 
                      value={formSalePrice} 
                      onChange={e => setFormSalePrice(e.target.value)}
                      className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-emerald-400 font-mono font-bold"
                    />
                    {parsedPrice > 0 && formatSecondaries(parsedPrice) && (
                      <span className="block text-[10px] text-slate-500 font-mono mt-1">
                        ≈ {formatSecondaries(parsedPrice)}
                      </span>
                    )}
                  </div>
                  <div>
                    <label className="block text-slate-400 mb-1">Precio Mayor ({baseMeta.short})</label>
                    <input 
                      type="number" 
                      step={baseCurrency === 'COP' ? '1' : '0.01'} 
                      value={formWholesalePrice} 
                      onChange={e => setFormWholesalePrice(e.target.value)}
                      className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-slate-100 font-mono"
                    />
                  </div>
                </div>
              </div>

              {/* Stock y Configuración Operativa */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div>
                  <label className="block text-slate-400 font-semibold mb-1">Stock Actual</label>
                  <input 
                    type="number" 
                    value={formCurrentStock} 
                    onChange={e => setFormCurrentStock(e.target.value)}
                    className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-slate-100 font-bold"
                  />
                </div>
                <div>
                  <label className="block text-slate-400 font-semibold mb-1">Alerta Mínimo</label>
                  <input 
                    type="number" 
                    value={formMinStockAlert} 
                    onChange={e => setFormMinStockAlert(e.target.value)}
                    className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-slate-100"
                  />
                </div>
                <div>
                  <label className="block text-slate-400 font-semibold mb-1">Tipo Producto</label>
                  <select 
                    value={formProductType} 
                    onChange={e => setFormProductType(e.target.value as any)}
                    className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-slate-100"
                  >
                    <option value="physical">Físico</option>
                    <option value="service">Servicio</option>
                    <option value="virtual">Virtual / Combo</option>
                  </select>
                </div>
                <div>
                  <label className="block text-slate-400 font-semibold mb-1">Unidad Medida</label>
                  <input 
                    type="text" 
                    value={formUnitMeasure} 
                    onChange={e => setFormUnitMeasure(e.target.value)}
                    placeholder="UND"
                    className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-slate-100"
                  />
                </div>
              </div>

              {/* Recipe / Combo Builder if product is virtual */}
              {formProductType === 'virtual' && (
                <div className="p-3.5 rounded-xl bg-purple-500/10 border border-purple-500/20 space-y-2">
                  <div className="font-bold text-purple-300 text-xs flex items-center justify-between">
                    <span className="flex items-center gap-1.5">
                      <Layers className="w-3.5 h-3.5" />
                      Configuración de Receta / Combo
                    </span>
                    <span className="text-[11px] font-mono text-purple-200">
                      Costo Dinámico: ${formComboItems.reduce((acc, c) => {
                        const child = items.find(it => it.id === c.product_id || it.product_id === c.product_id);
                        return acc + ((child?.cost_price || 0) * (c.quantity || 1));
                      }, 0).toFixed(2)}
                    </span>
                  </div>
                  <p className="text-[11px] text-purple-200/70">
                    Selecciona los productos componentes. El costo del combo se recalcula automáticamente a partir del costo de los ingredientes.
                  </p>
                  <div className="space-y-1.5 max-h-48 overflow-y-auto pt-1">
                    {items.filter(it => it.product_type !== 'virtual').map(subItem => {
                      const existing = formComboItems.find(c => c.product_id === subItem.id || c.product_id === subItem.product_id);
                      const isSelected = !!existing;
                      return (
                        <div key={subItem.id} className="flex items-center justify-between bg-slate-900/90 p-2 rounded-lg border border-slate-800">
                          <div>
                            <span className="text-slate-200 font-medium">{subItem.name}</span>
                            <span className="text-[10px] text-slate-400 ml-2 font-mono">(${subItem.cost_price.toFixed(2)})</span>
                          </div>
                          <div className="flex items-center gap-2">
                            {isSelected && (
                              <input 
                                type="number" 
                                min="1" 
                                value={existing.quantity} 
                                onChange={e => {
                                  const q = parseInt(e.target.value) || 1;
                                  setFormComboItems(formComboItems.map(c => c.product_id === subItem.id ? { ...c, quantity: q } : c));
                                }}
                                className="w-16 bg-slate-800 border border-slate-700 rounded px-1.5 py-0.5 text-center text-xs font-bold text-slate-100"
                              />
                            )}
                            <button
                              type="button"
                              onClick={() => {
                                if (isSelected) {
                                  setFormComboItems(formComboItems.filter(c => c.product_id !== subItem.id));
                                } else {
                                  setFormComboItems([...formComboItems, { product_id: subItem.id, product_name: subItem.name, quantity: 1 }]);
                                }
                              }}
                              className={`px-2.5 py-1 rounded text-[11px] font-bold ${isSelected ? 'bg-purple-600 text-white' : 'bg-slate-800 text-slate-400 hover:text-slate-200'}`}
                            >
                              {isSelected ? 'Incluido' : '+ Incluir'}
                            </button>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}

              <div>
                <label className="block text-slate-400 font-semibold mb-1 text-xs">
                  Foto del producto
                </label>
                <div className="flex items-center gap-3">
                  <div className="w-16 h-16 rounded-xl bg-slate-900 border border-slate-800 flex items-center justify-center overflow-hidden shrink-0">
                  {formImageUrl && !formImageUrl.startsWith('blob:') ? (
                      <img 
                        src={resolveImageUrl(formImageUrl, 'thumb') || formImageUrl} 
                        alt="Preview" 
                        className="w-full h-full object-cover"
                        onError={(e) => { const t = e.currentTarget; const fallback = formImageUrl; if (t.src !== fallback) t.src = fallback; else t.style.display='none'; }}
                      />
                    ) : (
                      <Package className="w-6 h-6 text-slate-600" />
                    )}
                  </div>
                  <div className="flex-1 space-y-1.5">
                    <div className="flex gap-2">
                      <input 
                        type="text" 
                        value={formImageUrl} 
                        onChange={e => setFormImageUrl(e.target.value)}
                        placeholder="https://... o selecciona un archivo"
                        className="flex-1 bg-slate-900 border border-slate-800 rounded-xl p-2 text-xs text-slate-100 font-mono"
                      />
                      <input
                        type="file"
                        ref={productImageInputRef}
                        onChange={handleProductImageFileChange}
                        accept="image/*"
                        className="hidden"
                      />
                      <button
                        type="button"
                        onClick={() => productImageInputRef.current?.click()}
                        disabled={isUploadingProductImage}
                        className="px-3 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-cyan-300 text-xs font-semibold flex items-center gap-1.5 border border-slate-700 shrink-0 active:scale-95 transition-all"
                      >
                        <Upload className="w-3.5 h-3.5 text-cyan-400" />
                        <span>{isUploadingProductImage ? 'Subiendo...' : 'Subir'}</span>
                      </button>
                    </div>
                    <p className="text-[10px] text-slate-500">
                      Sube una foto clara del producto.
                    </p>
                  </div>
                </div>
              </div>

              <div className="pt-3 border-t border-slate-800 flex justify-end gap-3">
                <button 
                  type="button" 
                  onClick={() => setShowProductModal(false)}
                  className="px-4 py-2 rounded-xl bg-slate-900 text-slate-400 hover:bg-slate-800 font-semibold"
                >
                  Cancelar
                </button>
                <button 
                  type="submit" 
                  className="px-4 py-2 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-white font-semibold shadow-md shadow-cyan-500/20"
                >
                  {editingProduct ? 'Guardar Cambios' : 'Registrar Producto'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* MODAL 2: Shrinkage / Merma */}
      {showShrinkageModal && shrinkageProduct && (
        <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="glass-panel w-full max-w-md p-6 rounded-2xl border border-slate-800 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <h4 className="text-base font-bold text-slate-100 flex items-center gap-2">
                <TrendingDown className="w-5 h-5 text-amber-400" />
                Registrar Merma / Pérdida
              </h4>
              <button onClick={() => setShowShrinkageModal(false)} className="text-slate-400 hover:text-white">
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleSaveShrinkage} className="space-y-3 text-xs">
              <div className="p-3 rounded-xl bg-slate-900 border border-slate-800">
                <div className="text-slate-400 text-[11px]">Producto seleccionado:</div>
                <div className="font-bold text-slate-100 text-sm">{shrinkageProduct.name}</div>
                <div className="text-[11px] text-cyan-400 mt-1">Stock actual: {shrinkageProduct.current_stock} {shrinkageProduct.unit_measure || 'UND'}</div>
              </div>

              <div>
                <label className="block text-slate-400 mb-1 font-semibold">Cantidad a Descontar *</label>
                <input 
                  type="number" 
                  step="0.01" 
                  required 
                  value={shrinkageQty} 
                  onChange={e => setShrinkageQty(e.target.value)} 
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-slate-100 font-bold" 
                />
              </div>

              <div>
                <label className="block text-slate-400 mb-1 font-semibold">Causa de Merma</label>
                <select 
                  value={shrinkageReason} 
                  onChange={e => setShrinkageReason(e.target.value as any)}
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-slate-200"
                >
                  <option value="Dañado/Vencido">Dañado / Vencido</option>
                  <option value="Pérdida/Robo">Pérdida / Extravío / Robo</option>
                  <option value="Consumo Interno">Consumo Interno / Merma Operativa</option>
                  <option value="Ajuste de Conteo">Ajuste de Conteo Físico</option>
                </select>
              </div>

              <div>
                <label className="block text-slate-400 mb-1 font-semibold">Justificación Detallada</label>
                <textarea 
                  value={shrinkageNote} 
                  onChange={e => setShrinkageNote(e.target.value)}
                  placeholder="Explique el motivo del descarte..."
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-slate-200"
                />
              </div>

              <div className="pt-3 border-t border-slate-800 flex justify-end gap-3">
                <button 
                  type="button" 
                  onClick={() => setShowShrinkageModal(false)}
                  className="px-4 py-2 rounded-xl bg-slate-900 text-slate-400 hover:bg-slate-800 font-semibold"
                >
                  Cancelar
                </button>
                <button 
                  type="submit" 
                  className="px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-bold shadow-md shadow-amber-500/20"
                >
                  Confirmar Descuento
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* MODAL 3: Stock Transfer between Branches */}
      {showTransferModal && (
        <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="glass-panel w-full max-w-lg p-6 rounded-2xl border border-slate-800 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <h4 className="text-base font-bold text-slate-100 flex items-center gap-2">
                <ArrowRightLeft className="w-5 h-5 text-blue-400" />
                Traslado de Mercancía Entre Sucursales
              </h4>
              <button onClick={() => setShowTransferModal(false)} className="text-slate-400 hover:text-white">
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleSaveTransfer} className="space-y-4 text-xs">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-slate-400 mb-1 font-semibold">Sucursal Origen</label>
                  <select 
                    value={transferOrigin}
                    onChange={e => setTransferOrigin(e.target.value)}
                    className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-slate-200"
                  >
                    {branches.map(b => (
                      <option key={b.id} value={b.id}>{b.name}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-slate-400 mb-1 font-semibold">Sucursal Destino</label>
                  <select 
                    value={transferDestination}
                    onChange={e => setTransferDestination(e.target.value)}
                    className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-slate-200"
                  >
                    {branches.map(b => (
                      <option key={b.id} value={b.id}>{b.name}</option>
                    ))}
                  </select>
                </div>
              </div>

              <div>
                <label className="block text-slate-400 mb-1 font-semibold">Producto a Transferir</label>
                <select 
                  value={transferProduct}
                  onChange={e => setTransferProduct(e.target.value)}
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-slate-200"
                >
                  {items.map(p => (
                    <option key={p.id} value={p.id}>
                      {p.name} (Stock: {p.current_stock})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-slate-400 mb-1 font-semibold">Cantidad a Despachar</label>
                <input 
                  type="number" 
                  value={transferQty} 
                  onChange={e => setTransferQty(e.target.value)}
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-slate-200 font-bold" 
                />
              </div>

              <div>
                <label className="block text-slate-400 mb-1 font-semibold">Nota de Despacho</label>
                <textarea 
                  value={transferNote} 
                  onChange={e => setTransferNote(e.target.value)}
                  placeholder="Número de guía o conductor responsable..."
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-slate-200"
                />
              </div>

              <div className="pt-4 border-t border-slate-800 flex justify-end gap-3">
                <button 
                  type="button" 
                  onClick={() => setShowTransferModal(false)}
                  className="px-4 py-2 rounded-xl bg-slate-900 text-slate-400 text-xs font-semibold hover:bg-slate-800"
                >
                  Cancelar
                </button>
                <button 
                  type="submit" 
                  className="px-4 py-2 rounded-xl bg-cyan-500 text-white text-xs font-semibold hover:bg-cyan-400 shadow-md shadow-cyan-500/20"
                >
                  Confirmar y Despachar
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* MODAL 4: Direct Stock Adjustment with Audit */}
      {showAdjustModal && (
        <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="glass-panel w-full max-w-md p-6 rounded-2xl border border-slate-800 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <h4 className="text-base font-bold text-slate-100 flex items-center gap-2">
                <SlidersHorizontal className="w-5 h-5 text-amber-400" />
                Ajuste Directo de Stock
              </h4>
              <button onClick={() => setShowAdjustModal(false)} className="text-slate-400 hover:text-white">
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleAdjustSubmit} className="space-y-3 text-xs">
              <div>
                <label className="block text-slate-400 font-semibold mb-1">Producto a Ajustar</label>
                <select 
                  value={adjustingProduct?.id || ''} 
                  onChange={e => {
                    const found = items.find(p => p.id === e.target.value);
                    setAdjustingProduct(found || null);
                    if (found && adjustMode === 'NEW_QUANTITY') {
                      setAdjustValue(found.current_stock.toString());
                    }
                  }}
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-slate-100"
                >
                  {items.map(p => (
                    <option key={p.id} value={p.id}>
                      {p.name} (Stock Actual: {p.current_stock})
                    </option>
                  ))}
                </select>
              </div>

              <div className="grid grid-cols-2 gap-2 p-1 bg-slate-900 rounded-xl border border-slate-800">
                <button
                  type="button"
                  onClick={() => {
                    setAdjustMode('NEW_QUANTITY');
                    if (adjustingProduct) setAdjustValue(adjustingProduct.current_stock.toString());
                  }}
                  className={`py-1.5 rounded-lg font-bold text-center transition-all ${adjustMode === 'NEW_QUANTITY' ? 'bg-cyan-500/20 text-cyan-400' : 'text-slate-400'}`}
                >
                  Fijar Conteo Real
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setAdjustMode('DELTA');
                    setAdjustValue('0');
                  }}
                  className={`py-1.5 rounded-lg font-bold text-center transition-all ${adjustMode === 'DELTA' ? 'bg-cyan-500/20 text-cyan-400' : 'text-slate-400'}`}
                >
                  Modificación (+ / -)
                </button>
              </div>

              <div>
                <label className="block text-slate-400 font-semibold mb-1">
                  {adjustMode === 'NEW_QUANTITY' ? 'Nueva Cantidad Total Física *' : 'Cantidad a Sumar o Restar (+/-) *'}
                </label>
                <input 
                  type="number" 
                  step="0.01"
                  required 
                  value={adjustValue}
                  onChange={e => setAdjustValue(e.target.value)}
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-emerald-400 font-mono font-bold text-sm"
                />
              </div>

              <div>
                <label className="block text-slate-400 font-semibold mb-1">Motivo del Ajuste</label>
                <select 
                  value={adjustReason}
                  onChange={e => setAdjustReason(e.target.value)}
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-slate-100"
                >
                  <option value="Inventario Físico / Conteo">Inventario Físico / Conteo General</option>
                  <option value="Pérdida / Rotura">Pérdida / Rotura en Depósito</option>
                  <option value="Consumo Interno / Uso Propio">Consumo Interno / Uso Propio</option>
                  <option value="Avería / Merma">Avería / Merma de Transporte</option>
                  <option value="Corrección de Entrada">Corrección de Entrada por Compra</option>
                  <option value="Donación">Donación o Promoción</option>
                </select>
              </div>

              <div>
                <label className="block text-slate-400 font-semibold mb-1">Justificación / Observaciones</label>
                <textarea 
                  rows={2}
                  value={adjustNotes}
                  onChange={e => setAdjustNotes(e.target.value)}
                  placeholder="Detalles sobre el conteo o auditoría..."
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-slate-100"
                />
              </div>

              <div className="pt-3 border-t border-slate-800 flex justify-end gap-3">
                <button
                  type="button"
                  onClick={() => setShowAdjustModal(false)}
                  className="px-4 py-2 rounded-xl bg-slate-900 text-slate-400 font-semibold"
                >
                  Cancelar
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-bold shadow-md shadow-amber-500/20"
                >
                  Guardar Ajuste
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* MODAL 5: Category Creation Modal */}
      {showCategoryModal && (
        <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="glass-panel w-full max-w-md p-6 rounded-2xl border border-slate-800 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <h4 className="text-base font-bold text-slate-100 flex items-center gap-2">
                <FolderTree className="w-5 h-5 text-indigo-400" />
                Registrar Nueva Categoría
              </h4>
              <button onClick={() => setShowCategoryModal(false)} className="text-slate-400 hover:text-white">
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleCreateCategory} className="space-y-3 text-xs">
              <div>
                <label className="block text-slate-400 font-semibold mb-1">Nombre de la Categoría *</label>
                <input 
                  type="text" 
                  required 
                  placeholder="Ej: Harinas y Granos"
                  value={newCatName} 
                  onChange={e => setNewCatName(e.target.value)}
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-slate-100"
                />
              </div>

              <div>
                <label className="block text-slate-400 font-semibold mb-1">Categoría Padre (Jerarquía Opcional)</label>
                <select 
                  value={newCatParentId} 
                  onChange={e => setNewCatParentId(e.target.value)}
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-slate-100"
                >
                  <option value="">Ninguna (Nivel Principal Raíz)</option>
                  {categories.map(c => (
                    <option key={c.id} value={c.id}>
                      {c.full_path || c.name}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-slate-400 font-semibold mb-1">Descripción</label>
                <textarea 
                  rows={2}
                  value={newCatDesc} 
                  onChange={e => setNewCatDesc(e.target.value)}
                  placeholder="Descripción de los artículos de esta categoría..."
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-slate-100"
                />
              </div>

              <div className="pt-3 border-t border-slate-800 flex justify-end gap-3">
                <button
                  type="button"
                  onClick={() => setShowCategoryModal(false)}
                  className="px-4 py-2 rounded-xl bg-slate-900 text-slate-400 font-semibold"
                >
                  Cancelar
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white font-bold shadow-md shadow-indigo-500/20"
                >
                  Guardar Categoría
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* MODAL 6: Excel Import / Export Flow (Plantilla Oficial 14 Campos) */}
      {showExcelModal && (
        <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="glass-panel w-full max-w-5xl p-6 rounded-2xl border border-slate-800 space-y-4 max-h-[92vh] overflow-y-auto">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <h4 className="text-base font-bold text-slate-100 flex items-center gap-2">
                <FileSpreadsheet className="w-5 h-5 text-emerald-400" />
                Importar o exportar Excel
              </h4>
              <button onClick={() => setShowExcelModal(false)} className="text-slate-400 hover:text-white">
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="space-y-4 text-xs">
              <p className="text-slate-300">
                Usa la plantilla oficial homologada con TRIAK POS (<span className="font-mono text-cyan-400">SKU, CodigoBarras, Nombre, Descripcion, Categoria, Costo_USD, PrecioVenta_USD, PrecioMayorista_USD, UnidadesPaquete, StockInicial, AlertaStock, TipoProducto, RegimenFiscal, UnidadMedida</span>). Al subirla podrás revisar y editar las filas antes de guardar.
              </p>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="p-4 rounded-xl bg-slate-900 border border-slate-800 space-y-2 flex flex-col justify-between">
                  <div>
                    <div className="font-bold text-slate-200 flex items-center gap-2">
                      <Download className="w-4 h-4 text-emerald-400" />
                      1. Plantilla Oficial TRIAK POS
                    </div>
                    <p className="text-slate-400 text-[11px] mt-1">
                      XLSX con hojas <strong className="text-slate-300">Plantilla_Inventario</strong> e <strong className="text-slate-300">Instrucciones</strong> y ejemplos precargados.
                    </p>
                  </div>
                  <button
                    onClick={handleDownloadTemplate}
                    className="w-full py-2 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-emerald-400 font-semibold hover:bg-emerald-500/20 transition-all flex items-center justify-center gap-1.5"
                  >
                    <Download className="w-3.5 h-3.5" />
                    <span>Descargar Plantilla Oficial XLSX</span>
                  </button>
                </div>

                <div className="p-4 rounded-xl bg-slate-900 border border-slate-800 space-y-2 flex flex-col justify-between">
                  <div>
                    <div className="font-bold text-slate-200 flex items-center gap-2">
                      <FileSpreadsheet className="w-4 h-4 text-cyan-400" />
                      2. Exportar Catálogo Actual
                    </div>
                    <p className="text-slate-400 text-[11px] mt-1">
                      Exporta todos los artículos activos en el mismo formato oficial de 14 columnas.
                    </p>
                  </div>
                  <button
                    onClick={handleExportExcel}
                    className="w-full py-2 rounded-lg bg-cyan-500/10 border border-cyan-500/30 text-cyan-400 font-semibold hover:bg-cyan-500/20 transition-all flex items-center justify-center gap-1.5"
                  >
                    <Download className="w-3.5 h-3.5" />
                    <span>Exportar Inventario ({items.length} items)</span>
                  </button>
                </div>
              </div>

              {/* Upload Box */}
              <div className="p-4 rounded-xl bg-slate-900 border border-slate-800 space-y-3">
                <div className="font-bold text-slate-200 flex items-center gap-2">
                  <Upload className="w-4 h-4 text-cyan-400" />
                  3. Cargar Archivo XLSX o CSV
                </div>

                <label className="border-2 border-dashed border-slate-800 hover:border-cyan-500/50 rounded-xl p-5 text-center text-slate-400 transition-colors block cursor-pointer">
                  <FileSpreadsheet className="w-8 h-8 mx-auto mb-2 text-cyan-400 opacity-80" />
                  <div className="font-medium text-slate-200">Haz clic aquí para seleccionar tu archivo Excel</div>
                  <div className="text-[10px] text-slate-500 mt-1">Formatos admitidos: .xlsx, .xls, .csv (detecta automáticamente encabezados en fila 3 o fila 1)</div>
                  <input
                    type="file"
                    accept=".xlsx, .xls, .csv"
                    onChange={handleFileUpload}
                    className="hidden"
                  />
                </label>

                {importError && (
                  <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/20 text-rose-400 text-xs whitespace-pre-line font-mono">
                    {importError}
                  </div>
                )}

                {importSuccessMsg && (
                  <div className="p-2.5 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-400 text-xs flex items-center gap-1.5 font-bold">
                    <Check className="w-4 h-4" />
                    {importSuccessMsg}
                  </div>
                )}

                {/* Editable Preload Table */}
                {importPreview.length > 0 && (
                  <div className="space-y-2 pt-2 border-t border-slate-800">
                    <div className="flex items-center justify-between text-xs font-bold text-slate-200">
                      <span>Revisar antes de guardar: {importPreview.length} filas detectadas</span>
                      <span className="text-emerald-400">Edita cualquier campo antes de confirmar</span>
                    </div>
                    <div className="max-h-64 overflow-auto rounded-lg border border-slate-800">
                      <table className="w-full text-left text-[11px] text-slate-300 border-collapse">
                        <thead className="bg-slate-950 text-slate-400 sticky top-0 z-10">
                          <tr>
                            <th className="p-2">SKU</th>
                            <th className="p-2">Nombre</th>
                            <th className="p-2">Categoría</th>
                            <th className="p-2">Costo $</th>
                            <th className="p-2">Venta $</th>
                            <th className="p-2">Mayor $</th>
                            <th className="p-2">Stock</th>
                            <th className="p-2">Tipo</th>
                            <th className="p-2">Fiscal</th>
                            <th className="p-2">Und</th>
                            <th className="p-2 text-center">×</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-800">
                          {importPreview.map((r, i) => (
                            <tr key={i} className="hover:bg-slate-800/30">
                              <td className="p-1.5">
                                <input
                                  value={r.SKU}
                                  onChange={e => handleUpdatePreviewRow(i, 'SKU', e.target.value)}
                                  className="w-24 bg-slate-950 border border-slate-800 rounded px-1.5 py-1 font-mono text-cyan-400"
                                />
                              </td>
                              <td className="p-1.5">
                                <input
                                  value={r.Nombre}
                                  onChange={e => handleUpdatePreviewRow(i, 'Nombre', e.target.value)}
                                  className="w-40 bg-slate-950 border border-slate-800 rounded px-1.5 py-1 text-slate-100"
                                />
                              </td>
                              <td className="p-1.5">
                                <input
                                  value={r.Categoria}
                                  onChange={e => handleUpdatePreviewRow(i, 'Categoria', e.target.value)}
                                  className="w-24 bg-slate-950 border border-slate-800 rounded px-1.5 py-1 text-slate-300"
                                />
                              </td>
                              <td className="p-1.5">
                                <input
                                  type="number"
                                  step="0.01"
                                  min="0"
                                  value={r.Costo_USD}
                                  onChange={e => handleUpdatePreviewRow(i, 'Costo_USD', Number(e.target.value))}
                                  className="w-16 bg-slate-950 border border-slate-800 rounded px-1.5 py-1 font-mono"
                                />
                              </td>
                              <td className="p-1.5">
                                <input
                                  type="number"
                                  step="0.01"
                                  min="0.01"
                                  value={r.PrecioVenta_USD}
                                  onChange={e => handleUpdatePreviewRow(i, 'PrecioVenta_USD', Number(e.target.value))}
                                  className="w-16 bg-slate-950 border border-slate-800 rounded px-1.5 py-1 font-mono text-emerald-400"
                                />
                              </td>
                              <td className="p-1.5">
                                <input
                                  type="number"
                                  step="0.01"
                                  min="0"
                                  value={r.PrecioMayorista_USD}
                                  onChange={e => handleUpdatePreviewRow(i, 'PrecioMayorista_USD', Number(e.target.value))}
                                  className="w-16 bg-slate-950 border border-slate-800 rounded px-1.5 py-1 font-mono"
                                />
                              </td>
                              <td className="p-1.5">
                                <input
                                  type="number"
                                  step="1"
                                  min="0"
                                  value={r.StockInicial}
                                  onChange={e => handleUpdatePreviewRow(i, 'StockInicial', Number(e.target.value))}
                                  className="w-16 bg-slate-950 border border-slate-800 rounded px-1.5 py-1 font-mono font-bold"
                                />
                              </td>
                              <td className="p-1.5">
                                <select
                                  value={r.TipoProducto}
                                  onChange={e => handleUpdatePreviewRow(i, 'TipoProducto', e.target.value)}
                                  className="bg-slate-950 border border-slate-800 rounded px-1 py-1 text-slate-200"
                                >
                                  <option value="Fisico">Fisico</option>
                                  <option value="Servicio">Servicio</option>
                                </select>
                              </td>
                              <td className="p-1.5">
                                <select
                                  value={r.RegimenFiscal}
                                  onChange={e => handleUpdatePreviewRow(i, 'RegimenFiscal', e.target.value)}
                                  className="bg-slate-950 border border-slate-800 rounded px-1 py-1 text-slate-200"
                                >
                                  <option value="Exento">Exento</option>
                                  <option value="IVA">IVA</option>
                                  <option value="ISLR">ISLR</option>
                                </select>
                              </td>
                              <td className="p-1.5">
                                <select
                                  value={r.UnidadMedida}
                                  onChange={e => handleUpdatePreviewRow(i, 'UnidadMedida', e.target.value)}
                                  className="bg-slate-950 border border-slate-800 rounded px-1 py-1 text-slate-200"
                                >
                                  <option value="UND">UND</option>
                                  <option value="KG">KG</option>
                                  <option value="LT">LT</option>
                                  <option value="CAJA">CAJA</option>
                                  <option value="PAQ">PAQ</option>
                                </select>
                              </td>
                              <td className="p-1.5 text-center">
                                <button
                                  type="button"
                                  onClick={() => handleRemovePreviewRow(i)}
                                  className="text-slate-500 hover:text-rose-400 p-1"
                                  title="Quitar fila"
                                >
                                  <Trash2 className="w-3.5 h-3.5" />
                                </button>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}
              </div>
            </div>

            <div className="pt-3 border-t border-slate-800 flex justify-end gap-3">
              <button 
                onClick={() => setShowExcelModal(false)}
                className="px-4 py-2 rounded-xl bg-slate-900 text-slate-400 font-semibold text-xs hover:bg-slate-800"
              >
                Cerrar
              </button>
              {importPreview.length > 0 && (
                <button
                  onClick={handleConfirmImport}
                  disabled={isImporting}
                  className="px-4 py-2 rounded-xl bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-bold text-xs shadow-md shadow-emerald-500/20 flex items-center gap-1.5"
                >
                  {isImporting ? (
                    <>
                      <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                      <span>Importando {importPreview.length} filas...</span>
                    </>
                  ) : (
                    <>
                      <Check className="w-3.5 h-3.5" />
                      <span>Confirmar e Importar {importPreview.length} Productos</span>
                    </>
                  )}
                </button>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Movimientos Movements Modal */}
      {showMovimientosModal && (
        <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-2 sm:p-4">
          <div className="glass-panel w-full max-w-4xl p-4 sm:p-6 rounded-2xl border border-slate-800 space-y-4 max-h-[90vh] flex flex-col">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800 shrink-0">
              <div className="flex items-center gap-2">
                <div className="p-2 rounded-xl bg-purple-500/10 text-purple-400 border border-purple-500/20">
                  <History className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="font-bold text-slate-100 text-sm sm:text-base">
                    {kardexProduct ? `Movimientos: ${kardexProduct.name}` : 'Libro Mayor de Inventario (Movimientos)'}
                  </h3>
                  <p className="text-[11px] text-slate-400">
                    {kardexProduct ? `SKU: ${kardexProduct.sku} | Stock Actual: ${kardexProduct.current_stock}` : 'Historial inmutable de entradas y salidas'}
                  </p>
                </div>
              </div>
              <button 
                onClick={() => setShowMovimientosModal(false)}
                className="p-1.5 rounded-xl bg-slate-900 border border-slate-800 text-slate-400 hover:text-white"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {/* Filter buttons */}
            <div className="flex items-center gap-2 shrink-0">
              <span className="text-xs text-slate-400">Filtrar flujo:</span>
              <div className="flex bg-slate-900 p-1 rounded-xl border border-slate-800 text-xs">
                <button
                  onClick={() => setMovimientosFilterType('ALL')}
                  className={`px-3 py-1 rounded-lg font-medium transition-all ${kardexFilterType === 'ALL' ? 'bg-purple-500/20 text-purple-400' : 'text-slate-400'}`}
                >
                  Todos
                </button>
                <button
                  onClick={() => setMovimientosFilterType('IN')}
                  className={`px-3 py-1 rounded-lg font-medium transition-all ${kardexFilterType === 'IN' ? 'bg-emerald-500/20 text-emerald-400' : 'text-slate-400'}`}
                >
                  Entradas (IN)
                </button>
                <button
                  onClick={() => setMovimientosFilterType('OUT')}
                  className={`px-3 py-1 rounded-lg font-medium transition-all ${kardexFilterType === 'OUT' ? 'bg-rose-500/20 text-rose-400' : 'text-slate-400'}`}
                >
                  Salidas (OUT)
                </button>
              </div>
            </div>

            {/* Table */}
            <div className="flex-1 overflow-y-auto rounded-xl border border-slate-800 bg-slate-950/40">
              {loadingMovimientos ? (
                <div className="py-12 text-center text-slate-400 flex flex-col items-center justify-center gap-2">
                  <RefreshCw className="w-5 h-5 animate-spin text-purple-400" />
                  <span className="text-xs">Cargando movimientos de Movimientos...</span>
                </div>
              ) : kardexTransactions.length === 0 ? (
                <div className="py-12 text-center text-slate-500 text-xs">
                  No se registraron movimientos en el Movimientos para esta consulta.
                </div>
              ) : (
                <table className="w-full text-left text-xs text-slate-300">
                  <thead className="bg-slate-900/90 sticky top-0 uppercase tracking-wider text-[10px] text-slate-400 border-b border-slate-800">
                    <tr>
                      <th className="p-3">Fecha</th>
                      {!kardexProduct && <th className="p-3">Producto / SKU</th>}
                      <th className="p-3">Tipo</th>
                      <th className="p-3">Motivo</th>
                      <th className="p-3 text-right">Cantidad</th>
                      <th className="p-3 text-right">Costo Unit.</th>
                      <th className="p-3 text-right">Costo Total</th>
                      <th className="p-3">Referencia / Glosa</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60 font-mono">
                    {kardexTransactions
                      .filter(tx => kardexFilterType === 'ALL' || tx.tx_type === kardexFilterType)
                      .map(tx => {
                        const isIn = tx.tx_type === 'IN';
                        return (
                          <tr key={tx.id} className="hover:bg-slate-900/40 transition-colors">
                            <td className="p-3 text-slate-400 whitespace-nowrap text-[11px]">
                              {tx.created_at ? tx.created_at.replace('T', ' ').substring(0, 16) : '-'}
                            </td>
                            {!kardexProduct && (
                              <td className="p-3 font-sans">
                                <div className="font-semibold text-slate-200">{tx.product_name || tx.product_id}</div>
                                <div className="text-[10px] text-slate-400 font-mono">{tx.product_sku}</div>
                              </td>
                            )}
                            <td className="p-3">
                              <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                                isIn 
                                  ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20' 
                                  : 'bg-rose-500/10 text-rose-400 border border-rose-500/20'
                              }`}>
                                {tx.tx_type}
                              </span>
                            </td>
                            <td className="p-3 text-slate-300 text-[11px] font-sans">
                              {tx.reason === 'PURCHASE' ? 'COMPRA' :
                               tx.reason === 'SALE' ? 'VENTA' :
                               tx.reason === 'SHRINKAGE' ? 'MERMA' :
                               tx.reason === 'MANUAL_ADJUSTMENT' ? 'AJUSTE MANUAL' :
                               tx.reason === 'COMBO_PACK' ? 'COMBO / PACK' : tx.reason}
                            </td>
                            <td className={`p-3 text-right font-bold ${isIn ? 'text-emerald-400' : 'text-rose-400'}`}>
                              {isIn ? `+${tx.quantity}` : `-${tx.quantity}`}
                            </td>
                            <td className="p-3 text-right text-slate-300">${Number(tx.unit_cost_usd || 0).toFixed(2)}</td>
                            <td className="p-3 text-right text-slate-100 font-semibold">${Number(tx.total_cost_usd || 0).toFixed(2)}</td>
                            <td className="p-3 text-slate-400 text-[11px] font-sans truncate max-w-[180px]" title={tx.reference_id || ''}>
                              {tx.reference_id || '-'}
                            </td>
                          </tr>
                        );
                      })}
                  </tbody>
                </table>
              )}
            </div>

            <div className="pt-3 border-t border-slate-800 flex justify-between items-center shrink-0">
              <span className="text-[11px] text-slate-400">
                Total movimientos auditados: <strong className="text-slate-200">{kardexTransactions.length}</strong>
              </span>
              <button
                onClick={() => setShowMovimientosModal(false)}
                className="px-4 py-2 rounded-xl bg-slate-900 border border-slate-800 hover:bg-slate-800 text-slate-300 text-xs font-semibold"
              >
                Cerrar
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default InventoryPage;
