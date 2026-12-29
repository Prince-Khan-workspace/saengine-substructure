/*---------------------------------------------------------------------------------------------
 *  Copyright (c) SAEngine contributors. All rights reserved.
 *  Licensed under the AGPL-3.0-only license. See LICENSE in the repository root for license information.
 *--------------------------------------------------------------------------------------------*/

import { registerCatalogGroups } from '../../saengineRibbon/browser/ribbonCatalog.contribution.js';
import { CATALOG_GROUPS } from './substructureRibbonCatalog.generated.js';

// The ribbon tools of the Substructure.
registerCatalogGroups(CATALOG_GROUPS);
