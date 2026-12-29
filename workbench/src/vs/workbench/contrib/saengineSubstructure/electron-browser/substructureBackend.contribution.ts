/*---------------------------------------------------------------------------------------------
 *  Copyright (c) SAEngine contributors. All rights reserved.
 *  Licensed under the AGPL-3.0-only license. See LICENSE in the repository root for license information.
 *--------------------------------------------------------------------------------------------*/

import { CommandsRegistry } from '../../../../platform/commands/common/commands.js';
import { IFemSolverService } from '../../../../platform/saengine/common/femSolver.js';
import { resolvePython } from '../../saengineProject/electron-browser/pythonRuntime.js';

/** What the Substructure editor asks the backend: the project folder (its saved files are read), and the columns to size. */
interface ISubstructureCommandArgs {
	readonly projectRoot: string;
	readonly columns?: readonly string[];
	/** The editor's substructure, unsaved edits included. */
	readonly substructureText?: string;
}

/** A backend answer of only `{problems}` becomes an error the caller shows. */
function orThrow<T extends object>(result: T): T {
	const { problems, foundations, substructure } = result as { problems?: unknown; foundations?: unknown; substructure?: unknown };
	if (Array.isArray(problems) && problems.length && foundations === undefined && substructure === undefined) {
		throw new Error(problems.map(String).join(' '));
	}
	return result;
}

/**
 * Part 9 Substructure: the design checks of the saved substructure, the sizing assistant, the
 * building model's footings as foundations (nothing written), and the one-time move of those
 * footings into a placeholder `substructure.json`. Internal: the Substructure editor and Run All
 * call them by id.
 */
CommandsRegistry.registerCommand('saengine.substructure.report', async (accessor, args: ISubstructureCommandArgs) => {
	const python = resolvePython(accessor);
	return orThrow(await accessor.get(IFemSolverService).substructureReport(python, args.projectRoot));
});

CommandsRegistry.registerCommand('saengine.substructure.size', async (accessor, args: ISubstructureCommandArgs) => {
	const python = resolvePython(accessor);
	return orThrow(await accessor.get(IFemSolverService).substructureSize(python, args.projectRoot, args.columns, args.substructureText));
});

CommandsRegistry.registerCommand('saengine.substructure.migrate', async (accessor, args: ISubstructureCommandArgs) => {
	const python = resolvePython(accessor);
	return orThrow(await accessor.get(IFemSolverService).substructureMigrate(python, args.projectRoot));
});

CommandsRegistry.registerCommand('saengine.substructure.ensureMigrated', async (accessor, args: ISubstructureCommandArgs) => {
	const python = resolvePython(accessor);
	return accessor.get(IFemSolverService).substructureEnsure(python, args.projectRoot);
});
