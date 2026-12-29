/*---------------------------------------------------------------------------------------------
 *  Copyright (c) SAEngine contributors. All rights reserved.
 *  Licensed under the AGPL-3.0-only license. See LICENSE in the repository root for license information.
 *--------------------------------------------------------------------------------------------*/

/*
 * The screens of SAEngine Substructure. In its tree this file takes the place of the single app's list of
 * the same name (scripts/split/assemble.py). What every program has stays in workbench.common.main.ts.
 */

// The ribbon tools
import './contrib/saengineSubstructure/browser/substructureRibbon.contribution.js';

// The foundations
import './contrib/saengineSubstructure/browser/saengineSubstructure.contribution.js';

// The Model Explorer
import './contrib/saengineModel/browser/saengineModel.contribution.js';

// Whether a project is open, its units and code pack, and the Properties panel
import './contrib/saengineModel/browser/projectState.contribution.js';

// No AI assistant yet, so no chat either
import './contrib/saengineProject/browser/noAssistant.contribution.js';
