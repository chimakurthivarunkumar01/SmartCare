"use strict";
var __importDefault = (this && this.__importDefault) || function (mod) {
    return (mod && mod.__esModule) ? mod : { "default": mod };
};
Object.defineProperty(exports, "__esModule", { value: true });
const express_1 = __importDefault(require("express"));
const database_1 = require("../config/database");
const authMiddleware_1 = require("../middleware/authMiddleware");
const router = express_1.default.Router();
// Get admin stats
router.get('/stats', authMiddleware_1.authMiddleware, async (req, res) => {
    try {
        const [patients] = await database_1.pool.execute('SELECT COUNT(*) as count FROM users WHERE role = "patient"');
        const [doctors] = await database_1.pool.execute('SELECT COUNT(*) as count FROM users WHERE role = "doctor"');
        const [appointments] = await database_1.pool.execute('SELECT COUNT(*) as count FROM appointments');
        const [pending] = await database_1.pool.execute('SELECT COUNT(*) as count FROM appointments WHERE status = "pending"');
        res.json({
            totalPatients: patients[0].count,
            totalDoctors: doctors[0].count,
            totalAppointments: appointments[0].count,
            pendingAppointments: pending[0].count
        });
    }
    catch (error) {
        res.status(500).json({ error: 'Failed to fetch stats' });
    }
});
exports.default = router;
